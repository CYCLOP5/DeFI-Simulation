import { useRef, useCallback, useMemo, useEffect, useState, useImperativeHandle, forwardRef } from "react";
import ForceGraph3D from "react-force-graph-3d";
import * as THREE from "three";
import { forceCollide } from "d3-force-3d";

/* -- GNN risk score colour palette ---------------------------------- */
function riskColor(score) {
  if (score >= 0.8) return "#cc0000";   // deep red  - imminent cascading failure
  if (score >= 0.6) return "#ff2a6d";   // red       - high risk
  if (score >= 0.4) return "#ff8c00";   // orange    - moderate risk
  if (score >= 0.2) return "#ffd700";   // yellow    - low risk
  return "#00e676";                      // green     - overcollateralized safety
}

/* -- Simulation-derived failure status colours (from bak) ------------ */
const STATUS_COLORS = {
  Liquidated: "#ff2a6d",    // crisis red
  "At Risk":  "#ff8c00",   // orange warning
  Safe:       "#00e676",    // green
};

/* -- Category colours (fallback when no risk score) ------------------ */
const CATEGORY_COLORS = {
  "Trading & Exchanges": "#00e5ff",
  "Lending, Borrowing & Real World Assets": "#7c4dff",
  "Staking & Liquid Staking": "#ffd700",
  "Derivatives & Options": "#ff2a6d",
  "Yield & Aggregators": "#00e676",
};

/* -- Layout tuning constants ----------------------------------------- */
const NODE_HARD_CAP = 400;
const CHARGE_STRENGTH = -300;
const CHARGE_MAX_DIST = 800;
const COLLISION_PAD = 4;
const LINK_DIST_HIGH = 250;
const LINK_DIST_MED = 400;
const LINK_DIST_LOW = 600;
const CENTER_STRENGTH = 0.04;

/**
 * 3D Force-Directed network graph for the DeFi smart-contract topology.
 *
 * Nodes represent DeFi protocols / smart contracts.
 * Colour coding is based on the GNN's predicted liquidation risk score:
 *   Deep Red  -> imminent cascading failure
 *   Green     -> overcollateralized safety
 */
const NetworkGraph3D = forwardRef(function NetworkGraph3D({
  graphData,
  statusMap = {},
  contagionSet: contagionSetProp,
  contagionActive: contagionActiveProp = false,
  contagionLinks: contagionLinksProp,
  width,
  height,
  onNodeClick,
  onBackgroundClick,
  maxNodes = Infinity,
}, ref) {
  const fgRef = useRef();
  const [mounted, setMounted] = useState(false);

  /* -- Contagion state lives in refs to avoid triggering enriched/nodeThreeObject -- */
  const contagionActiveRef = useRef(contagionActiveProp);
  const contagionSetRef = useRef(contagionSetProp);
  const contagionLinksRef = useRef(contagionLinksProp);

  /* -- statusMap ref for imperative contagion visuals -- */
  const statusMapRef = useRef(statusMap);
  useEffect(() => { statusMapRef.current = statusMap; }, [statusMap]);

  /* ═══════════════════════════════════════════════════════════════════
     Imperative contagion visual update — mutates cached meshes directly.
     Zero React re-renders.  O(N) walk over the mesh cache.
     ═══════════════════════════════════════════════════════════════════ */
  const applyContagionVisuals = useCallback(() => {
    const cache = meshCacheRef.current;
    const active = contagionActiveRef.current;
    const revealed = contagionSetRef.current;

    if (cache.size === 0) return;

    for (const [nodeId, mesh] of cache) {
      const node = mesh.__nodeData;
      if (!node) continue;

      const baseVal = node._baseVal ?? node.val ?? 1;
      let color, opacity, emissive, scale;

      if (active && revealed) {
        if (revealed.has(nodeId)) {
          // Revealed during cascade — colour by simulation failure status
          const st = statusMapRef.current[nodeId];
          const isHit = st === "Liquidated" || st === "At Risk";
          color = isHit ? (STATUS_COLORS[st] || "#ff2a6d") : node.color;
          scale = baseVal * (isHit ? 1.8 : 1.0) * 1.2;
          opacity = 1.0;
          emissive = isHit ? 0.7 : 0.35;
        } else {
          // Not yet revealed — dim ghost
          color = "#3c3c50";
          scale = baseVal * 0.25 * 1.2;
          opacity = 0.06;
          emissive = 0;
        }
      } else {
        // Normal appearance
        color = node.color;
        scale = baseVal * 1.2;
        opacity = 0.9;
        emissive = 0.25;
      }

      const mat = mesh.material;
      mat.color.set(color);
      mat.opacity = opacity;
      mat.emissive.set(color);
      mat.emissiveIntensity = emissive;
      mat.depthWrite = opacity > 0.3;
      mat.needsUpdate = true;
      mesh.scale.setScalar(scale);
      mesh.renderOrder = opacity > 0.3 ? 1 : 0;
    }
  }, []);

  // Keep contagion refs in sync with props, then imperatively update meshes
  useEffect(() => {
    contagionActiveRef.current = contagionActiveProp;
    contagionSetRef.current = contagionSetProp;
    contagionLinksRef.current = contagionLinksProp;
    applyContagionVisuals();
  }, [contagionActiveProp, contagionSetProp, contagionLinksProp, applyContagionVisuals]);

  useEffect(() => { setMounted(true); }, []);

  /* -- Geometry cache ------------------------------------------------ */
  const geometries = useMemo(() => ({
    large: new THREE.SphereGeometry(1, 12, 12),
    medium: new THREE.SphereGeometry(1, 8, 8),
    small: new THREE.SphereGeometry(1, 6, 6),
  }), []);

  /* -- Node mesh cache ----------------------------------------------- */
  const meshCacheRef = useRef(new Map());

  /* == enriched ====================================================== */
  const enriched = useMemo(() => {
    if (!graphData) return { nodes: [], links: [] };

    const allNodes = graphData.nodes || [];
    const allLinks = graphData.links || graphData.edges || [];
    const hasStatus = Object.keys(statusMap).length > 0;

    // ── risk-aware culling (with failure-state prioritization) ──────
    const riskOf = (n) => n.gnn_risk_score ?? n.risk_score ?? 0;

    let pickedNodes;
    let kept;

    if (hasStatus) {
      // Post-simulation: prioritize Liquidated > At Risk > Safe (like bak)
      const liquidated = [], atRisk = [], safe = [];
      for (const n of allNodes) {
        const st = statusMap[n.id];
        if (st === "Liquidated") liquidated.push(n);
        else if (st === "At Risk") atRisk.push(n);
        else safe.push(n);
      }
      const byRisk = (a, b) => riskOf(b) - riskOf(a);
      liquidated.sort(byRisk); atRisk.sort(byRisk); safe.sort(byRisk);

      const bucket = [];
      bucket.push(...liquidated.slice(0, NODE_HARD_CAP));
      const r1 = NODE_HARD_CAP - bucket.length;
      if (r1 > 0) bucket.push(...atRisk.slice(0, r1));
      const r2 = NODE_HARD_CAP - bucket.length;
      if (r2 > 0) bucket.push(...safe.slice(0, r2));

      kept = new Set(bucket.map((n) => n.id));
      pickedNodes = bucket;
    } else {
      // Pre-simulation: use risk-aware culling as before
      const PERIPHERY_RISK_FLOOR = 0.15;

      // Build adjacency lookup from links
      const neighborIds = new Map();
      for (const l of allLinks) {
        const s = l.source?.id ?? l.source;
        const t = l.target?.id ?? l.target;
        if (!neighborIds.has(s)) neighborIds.set(s, new Set());
        if (!neighborIds.has(t)) neighborIds.set(t, new Set());
        neighborIds.get(s).add(t);
        neighborIds.get(t).add(s);
      }

      // Phase 1: unconditionally keep important nodes
      const important = new Set();
      for (const n of allNodes) {
        const tier = n.tier || "";
        if (tier === "super_core" || tier === "core" || riskOf(n) >= PERIPHERY_RISK_FLOOR) {
          important.add(n.id);
        }
      }

      // Phase 2: keep periphery nodes connected to any important node
      kept = new Set(important);
      for (const n of allNodes) {
        if (kept.has(n.id)) continue;
        const nbs = neighborIds.get(n.id);
        if (nbs) {
          for (const nb of nbs) {
            if (important.has(nb)) { kept.add(n.id); break; }
          }
        }
      }

      // Phase 3: hard-cap by risk score
      if (kept.size > NODE_HARD_CAP) {
        const sorted = [...allNodes]
          .filter((n) => kept.has(n.id))
          .sort((a, b) => riskOf(b) - riskOf(a));
        pickedNodes = sorted.slice(0, NODE_HARD_CAP);
        kept.clear();
        for (const n of pickedNodes) kept.add(n.id);
      } else {
        pickedNodes = allNodes.filter((n) => kept.has(n.id));
      }

      // Phase 4: collapse culled peripherals into a summary node
      const culledCount = allNodes.length - pickedNodes.length;
      if (culledCount > 0) {
        pickedNodes.push({
          id: "__safe_cluster__",
          name: `${culledCount} safe protocols (collapsed)`,
          category: "Safe Cluster",
          tier: "periphery",
          gnn_risk_score: 0.02,
          risk_score: 0.02,
        });
        kept.add("__safe_cluster__");
      }
    }

    const filteredLinks = allLinks.filter(
      (l) => kept.has(l.source?.id ?? l.source) && kept.has(l.target?.id ?? l.target)
    );

    // Enrich with colour + size
    const culledCount = allNodes.length - pickedNodes.length;
    const nodes = pickedNodes.map((n) => {
      const risk = riskOf(n);
      // Post-simulation: colour by failure status. Pre-sim: colour by GNN risk.
      const color = hasStatus
        ? (STATUS_COLORS[statusMap[n.id]] || STATUS_COLORS.Safe)
        : riskColor(risk);
      const val = n.id === "__safe_cluster__"
        ? Math.max(1.5, Math.log2(culledCount + 1))
        : Math.max(0.8, risk * 3 + 0.6);
      return { ...n, color, val, _baseVal: val, _opacity: 0.9, _emissiveIntensity: 0.25 };
    });

    const links = filteredLinks.map((l) => ({ ...l }));

    meshCacheRef.current.clear();
    return { nodes, links };
  }, [graphData, statusMap, maxNodes]);

  /* -- Expose camera helpers ----------------------------------------- */
  useImperativeHandle(ref, () => ({
    focusNode(nodeId, distance = 120) {
      const fg = fgRef.current;
      if (!fg) return;
      const node = enriched.nodes.find((n) => n.id === nodeId);
      if (!node || node.x == null) return;
      fg.cameraPosition(
        { x: node.x, y: node.y, z: node.z + distance },
        { x: node.x, y: node.y, z: node.z },
        1200
      );
    },
    zoomToFit(duration = 800) {
      fgRef.current?.zoomToFit(duration, 80);
    },
    stopPhysics() {
      const fg = fgRef.current;
      if (!fg || typeof fg.d3Force !== 'function') return;
      try {
        if (typeof fg.cooldownTime === 'function') fg.cooldownTime(0);
        if (typeof fg.d3AlphaTarget === 'function') {
          try { fg.d3AlphaTarget(0); } catch (_) { }
        }
        setTimeout(() => {
          if (fgRef.current && typeof fgRef.current.cooldownTime === 'function') {
            fgRef.current.cooldownTime(10000);
          }
        }, 100);
      } catch (_) { }
    },
    pauseRendering() { fgRef.current?.pauseAnimation(); },
    resumeRendering() { fgRef.current?.resumeAnimation(); },
  }), [enriched.nodes]);

  /* -- nodeThreeObject ----------------------------------------------- */
  const nodeThreeObject = useCallback((node) => {
    const radius = (node.val || 1) * 1.2;
    const geo = radius > 2.5 ? geometries.large : radius > 1.5 ? geometries.medium : geometries.small;
    const mat = new THREE.MeshLambertMaterial({
      color: node.color,
      transparent: true,
      opacity: node._opacity ?? 0.9,
      emissive: node.color,
      emissiveIntensity: node._emissiveIntensity ?? 0.25,
      depthWrite: (node._opacity ?? 0.9) > 0.3,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.renderOrder = (node._opacity ?? 0.9) > 0.3 ? 1 : 0;
    mesh.scale.setScalar(radius);
    mesh.__nodeData = node;
    meshCacheRef.current.set(node.id, mesh);
    return mesh;
  }, [geometries]);

  /* == Force layout configuration ==================================== */
  useEffect(() => {
    const fg = fgRef.current;
    if (!fg || !mounted || enriched.nodes.length === 0) return;

    let zoomTimer = null;
    const timer = setTimeout(() => {
      const fgInstance = fgRef.current;
      if (!fgInstance || typeof fgInstance.d3ReheatSimulation !== 'function') return;

      try {
        const charge = fgInstance.d3Force('charge');
        if (charge) {
          charge.strength(CHARGE_STRENGTH);
          charge.distanceMax(CHARGE_MAX_DIST);
        }
        const center = fgInstance.d3Force('center');
        if (center) center.strength(CENTER_STRENGTH);

        fgInstance.d3Force('collide', forceCollide((node) => {
          const r = (node.val || 1) * 1.5 + COLLISION_PAD;
          return r;
        }).iterations(2));

        fgInstance.d3ReheatSimulation();
      } catch (err) {
        console.warn("Simulation reheat skipped:", err);
      }

      zoomTimer = setTimeout(() => {
        if (fgRef.current) fgRef.current.zoomToFit(600, 80);
      }, 1200);
    }, 10);

    return () => { clearTimeout(timer); clearTimeout(zoomTimer); };
  }, [mounted, enriched]);

  /* -- Particle filter (top 150 links by weight) --------------------- */
  const particleFilter = useMemo(() => {
    if (!enriched.links?.length) return new Set();
    const sorted = [...enriched.links].sort((a, b) => (b.weight ?? b.value ?? 0) - (a.weight ?? a.value ?? 0));
    return new Set(
      sorted.slice(0, Math.min(150, sorted.length))
        .map((l) => `${l.source?.id ?? l.source}-${l.target?.id ?? l.target}`)
    );
  }, [enriched.links]);

  /* -- Link speed map ------------------------------------------------ */
  const linkSpeedMap = useMemo(() => {
    const map = new Map();
    if (!enriched.links) return map;
    for (const l of enriched.links) {
      const key = `${l.source?.id ?? l.source}-${l.target?.id ?? l.target}`;
      map.set(key, 0.001 + Math.random() * 0.007);
    }
    return map;
  }, [enriched.links]);

  /* -- Link callbacks (contagion-aware via refs) ---------------------- */
  const linkColor = useCallback((link) => {
    const src = link.source?.id ?? link.source;
    const tgt = link.target?.id ?? link.target;
    const key = `${src}-${tgt}`;
    const keyRev = `${tgt}-${src}`;
    const active = contagionActiveRef.current;
    const cLinks = contagionLinksRef.current;

    if (active && cLinks) {
      if (cLinks.has(key) || cLinks.has(keyRev)) return "rgba(255,42,109,0.7)";
      return "rgba(40,40,60,0.04)";
    }

    const cp = link.contagion_potential ?? 0;
    if (cp > 0.7) return "rgba(255,42,109,0.5)";
    if (cp > 0.4) return "rgba(255,140,0,0.35)";
    return particleFilter.has(key) ? "rgba(50,224,196,0.25)" : "rgba(50,224,196,0.08)";
  }, [particleFilter]);

  const linkWidth = useCallback((link) => {
    const active = contagionActiveRef.current;
    const cLinks = contagionLinksRef.current;
    if (active && cLinks) {
      const src = link.source?.id ?? link.source;
      const tgt = link.target?.id ?? link.target;
      if (cLinks.has(`${src}-${tgt}`) || cLinks.has(`${tgt}-${src}`)) return 1.2;
      return 0.1;
    }
    return 0.4;
  }, []);

  const linkParticles = useCallback((link) => {
    const src = link.source?.id ?? link.source;
    const tgt = link.target?.id ?? link.target;
    const key = `${src}-${tgt}`;
    const keyRev = `${tgt}-${src}`;
    const active = contagionActiveRef.current;
    const cLinks = contagionLinksRef.current;

    if (active && cLinks) {
      return (cLinks.has(key) || cLinks.has(keyRev)) ? 5 : 0;
    }
    return particleFilter.has(key) ? (1 + Math.floor(Math.random() * 2)) : 0;
  }, [particleFilter]);

  const linkParticleWidth = useCallback((link) => {
    const active = contagionActiveRef.current;
    const cLinks = contagionLinksRef.current;
    if (active && cLinks) {
      const src = link.source?.id ?? link.source;
      const tgt = link.target?.id ?? link.target;
      if (cLinks.has(`${src}-${tgt}`) || cLinks.has(`${tgt}-${src}`)) return 3.0;
    }
    return 0.8;
  }, []);

  const linkParticleSpeed = useCallback((link) => {
    const key = `${link.source?.id ?? link.source}-${link.target?.id ?? link.target}`;
    return linkSpeedMap.get(key) || 0.003;
  }, [linkSpeedMap]);

  const linkParticleColor = useCallback((link) => {
    const active = contagionActiveRef.current;
    const cLinks = contagionLinksRef.current;
    if (active && cLinks) {
      const src = link.source?.id ?? link.source;
      const tgt = link.target?.id ?? link.target;
      if (cLinks.has(`${src}-${tgt}`) || cLinks.has(`${tgt}-${src}`)) return "#ff2a6d";
    }
    return "#32e0c4";
  }, []);

  const linkDistanceFn = useCallback((link) => {
    const val = link.weight ?? link.value ?? 0;
    return val > 0.5 ? LINK_DIST_HIGH : val > 0.1 ? LINK_DIST_MED : LINK_DIST_LOW;
  }, []);

  if (!mounted) return null;

  return (
    <ForceGraph3D
      ref={fgRef}
      graphData={enriched}
      width={width}
      height={height}
      backgroundColor="rgba(0,0,0,0)"
      nodeThreeObject={nodeThreeObject}
      nodeLabel={(n) => {
        const risk = n.gnn_risk_score ?? n.risk_score ?? 0;
        const riskPct = (risk * 100).toFixed(1);
        const rCol = riskColor(risk);
        return `<div style="background:rgba(10,10,18,0.92);padding:8px 14px;border-radius:10px;border:1px solid rgba(255,255,255,0.08);font-family:Inter,sans-serif;font-size:12px;line-height:1.5;backdrop-filter:blur(8px);">
          <strong style="color:#fff">${n.name}</strong><br/>
          <span style="color:#999">${n.category || "DeFi"}</span> &middot;
          <span style="color:${rCol}">${riskPct}% risk</span>
        </div>`;
      }}
      linkColor={linkColor}
      linkWidth={linkWidth}
      linkOpacity={0.35}
      linkDirectionalParticles={linkParticles}
      linkDirectionalParticleWidth={linkParticleWidth}
      linkDirectionalParticleSpeed={linkParticleSpeed}
      linkDirectionalParticleColor={linkParticleColor}
      onNodeClick={onNodeClick}
      onBackgroundClick={onBackgroundClick}
      enableNodeDrag={false}
      warmupTicks={200}
      cooldownTime={10000}
      d3AlphaDecay={0.02}
      d3VelocityDecay={0.2}
      d3AlphaMin={0.001}
      dagMode={null}
      linkDistance={linkDistanceFn}
      nodeRelSize={1.5}
    />
  );
});

export default NetworkGraph3D;
