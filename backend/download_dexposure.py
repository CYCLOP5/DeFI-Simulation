"""
download defi datasets for st-gnn training.

datasets:
  1. dexposure  — inter-protocol credit exposure network (github/dthinkr)
  2. defillama  — daily tvl per protocol via free api
  3. defillama stablecoins — mcap / peg deviation time series
"""

from __future__ import annotations

import asyncio
import gc
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import aiohttp
import ijson
import polars as pl

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"
DEXPOSURE_DIR = RAW_DIR / "dexposure"
DEFILLAMA_DIR = RAW_DIR / "defillama"
STABLES_DIR = RAW_DIR / "defillama_stables"

DEXPOSURE_REPO = "https://github.com/dthinkr/DeXposure.git"
DEFILLAMA_PROTOCOLS_URL = "https://api.llama.fi/protocols"
DEFILLAMA_PROTOCOL_TVL_URL = "https://api.llama.fi/protocol/{slug}"
DEFILLAMA_STABLES_URL = "https://stablecoins.llama.fi/stablecoins?includePrices=true"
DEFILLAMA_STABLE_HIST_URL = "https://stablecoins.llama.fi/stablecoin/{id}"

CONCURRENT_REQUESTS = 8
RATE_LIMIT_DELAY = 0.15


def _ensure_dirs() -> None:
    for d in (DEXPOSURE_DIR, DEFILLAMA_DIR, STABLES_DIR):
        d.mkdir(parents=True, exist_ok=True)


def clone_dexposure() -> Path:
    """sparse-clone dexposure repo, pulling only ./data with lfs."""
    clone_target = RAW_DIR / "_dexposure_repo"

    if clone_target.exists():
        print(f"[dexposure] repo already cloned at {clone_target}")
        return clone_target / "data"

    print("[dexposure] sparse-cloning dthinkr/DeXposure (lfs) ...")
    subprocess.run(
        [
            "git", "clone", "--filter=blob:none", "--sparse",
            DEXPOSURE_REPO, str(clone_target),
        ],
        check=True,
    )
    subprocess.run(
        ["git", "sparse-checkout", "set", "data"],
        cwd=str(clone_target),
        check=True,
    )
    subprocess.run(
        ["git", "lfs", "pull"],
        cwd=str(clone_target),
        check=True,
    )
    print("[dexposure] clone + lfs pull complete")
    return clone_target / "data"


def parse_dexposure_snapshots(data_dir: Path) -> None:
    """stream temporal json network snapshots → chunked node / edge parquet."""
    json_candidates = sorted(data_dir.glob("historical-network_week_*.json"))
    if not json_candidates:
        print("[dexposure] no historical-network json files found, skipping parse")
        return

    FLUSH_EVERY = 200
    node_chunk_idx = 0
    edge_chunk_idx = 0

    for jpath in json_candidates:
        size_gb = jpath.stat().st_size / 1e9
        print(f"[dexposure] streaming {jpath.name} ({size_gb:.2f} GB) via ijson ...")

        node_buf: list[dict] = []
        edge_buf: list[dict] = []
        dates_seen = 0

        with open(jpath, "rb") as fh:
            current_date = None
            parser = ijson.parse(fh, use_float=True)

            for prefix, event, value in parser:
                if prefix == "data" and event == "map_key":
                    current_date = value
                    dates_seen += 1

                    if dates_seen % FLUSH_EVERY == 0:
                        if node_buf:
                            _flush_parquet(
                                node_buf, DEXPOSURE_DIR / "nodes",
                                node_chunk_idx, "nodes",
                            )
                            node_chunk_idx += 1
                            node_buf = []
                        if edge_buf:
                            _flush_parquet(
                                edge_buf, DEXPOSURE_DIR / "edges",
                                edge_chunk_idx, "edges",
                            )
                            edge_chunk_idx += 1
                            edge_buf = []
                        gc.collect()
                        print(f"  [{dates_seen} dates streamed, RAM freed]")

                elif prefix.endswith(".nodes.item") and event == "end_map":
                    pass

                elif prefix.endswith(".nodes.item.id"):
                    node_buf.append({
                        "date": current_date,
                        "node_id": value,
                    })

                elif prefix.endswith(".nodes.item.size"):
                    if node_buf:
                        node_buf[-1]["size"] = value

                elif prefix.endswith(".nodes.item.composition") and event == "end_map":
                    pass

                elif ".nodes.item.composition." in prefix and event in ("number", "string"):
                    if node_buf:
                        comp = node_buf[-1].setdefault("_comp", {})
                        token = prefix.rsplit(".", 1)[-1]
                        comp[token] = float(value) if isinstance(value, (int, float)) else 0.0

                elif prefix.endswith(".links.item.source"):
                    edge_buf.append({
                        "date": current_date,
                        "source": value,
                    })

                elif prefix.endswith(".links.item.target"):
                    if edge_buf:
                        edge_buf[-1]["target"] = value

                elif prefix.endswith(".links.item.size"):
                    if edge_buf:
                        edge_buf[-1]["size"] = value

                elif ".links.item.composition." in prefix and event in ("number", "string"):
                    if edge_buf:
                        comp = edge_buf[-1].setdefault("_comp", {})
                        token = prefix.rsplit(".", 1)[-1]
                        comp[token] = float(value) if isinstance(value, (int, float)) else 0.0

        for row in node_buf:
            comp = row.pop("_comp", {})
            if comp:
                row["n_tokens"] = len(comp)
                row["top_token"] = max(comp, key=comp.get) if comp else None
                row["top_token_share"] = max(comp.values()) if comp else 0.0

        for row in edge_buf:
            comp = row.pop("_comp", {})
            if comp:
                row["n_tokens"] = len(comp)
                row["top_token"] = max(comp, key=comp.get) if comp else None
                row["top_token_share"] = max(comp.values()) if comp else 0.0

        if node_buf:
            _flush_parquet(
                node_buf, DEXPOSURE_DIR / "nodes",
                node_chunk_idx, "nodes",
            )
            node_chunk_idx += 1
        if edge_buf:
            _flush_parquet(
                edge_buf, DEXPOSURE_DIR / "edges",
                edge_chunk_idx, "edges",
            )
            edge_chunk_idx += 1

        del node_buf, edge_buf
        gc.collect()
        print(f"[dexposure] done streaming {jpath.name} ({dates_seen} dates)")

    _merge_chunks(DEXPOSURE_DIR / "nodes", DEXPOSURE_DIR / "nodes.parquet", "nodes")
    _merge_chunks(DEXPOSURE_DIR / "edges", DEXPOSURE_DIR / "edges.parquet", "edges")


def _finalize_comp_fields(rows: list[dict]) -> None:
    """extract top_token / n_tokens from _comp dict, in-place."""
    for row in rows:
        comp = row.pop("_comp", {})
        if comp:
            row["n_tokens"] = len(comp)
            row["top_token"] = max(comp, key=comp.get) if comp else None
            row["top_token_share"] = max(comp.values()) if comp else 0.0


def _flush_parquet(
    rows: list[dict],
    chunk_dir: Path,
    chunk_idx: int,
    label: str,
) -> None:
    """write a buffer of dicts to a numbered parquet chunk."""
    _finalize_comp_fields(rows)
    chunk_dir.mkdir(parents=True, exist_ok=True)
    path = chunk_dir / f"chunk_{chunk_idx:04d}.parquet"
    df = pl.DataFrame(rows)
    df.write_parquet(path, compression="zstd", compression_level=3)
    print(f"  [dexposure] wrote {label} chunk {chunk_idx:04d} ({len(df)} rows, {path.stat().st_size / 1e6:.1f} MB)")
    del df


def _merge_chunks(chunk_dir: Path, out_path: Path, label: str) -> None:
    """merge chunk parquets into single output file via lazy scan."""
    if not chunk_dir.exists():
        return
    chunks = sorted(chunk_dir.glob("chunk_*.parquet"))
    if not chunks:
        return

    print(f"[dexposure] merging {len(chunks)} {label} chunks → {out_path.name} ...")
    lf = pl.scan_parquet(chunks)
    lf.sink_parquet(out_path, compression="zstd", compression_level=3)
    total = pl.scan_parquet(out_path).select(pl.len()).collect().item()
    print(f"[dexposure] wrote {out_path} ({total:,} rows)")

    for c in chunks:
        c.unlink()
    chunk_dir.rmdir()


def copy_dexposure_mappings(data_dir: Path) -> None:
    """copy mapping jsons + metadata csv into output directory."""
    mapping_dir = data_dir / "mapping"
    targets = [
        data_dir / "meta_df.csv",
        mapping_dir / "id_to_info.json",
        mapping_dir / "token_to_protocol.json",
        mapping_dir / "rev_map.json",
    ]
    for src in targets:
        if src.exists():
            dst = DEXPOSURE_DIR / src.name
            shutil.copy2(src, dst)
            print(f"[dexposure] copied {src.name}")


def copy_dexposure_network_csvs(data_dir: Path) -> None:
    """copy pre-built network csvs (ftx/terra crisis snapshots) → parquet."""
    net_dir = data_dir / "network_data"
    if not net_dir.exists():
        return
    for csv_path in sorted(net_dir.glob("*.csv")):
        try:
            df = pl.read_csv(csv_path, ignore_errors=True)
            pq_path = DEXPOSURE_DIR / f"{csv_path.stem}.parquet"
            df.write_parquet(pq_path, use_pyarrow=True, compression="zstd")
            print(f"[dexposure] converted {csv_path.name} → parquet ({len(df)} rows)")
        except Exception as exc:
            print(f"[dexposure] skipped {csv_path.name}: {exc}")


async def _fetch_json(
    session: aiohttp.ClientSession,
    url: str,
    sem: asyncio.Semaphore,
) -> dict | list | None:
    """fetch json with semaphore rate limiting."""
    async with sem:
        await asyncio.sleep(RATE_LIMIT_DELAY)
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=120)) as resp:
                if resp.status != 200:
                    print(f"  [warn] {url} → {resp.status}")
                    return None
                return await resp.json(content_type=None)
        except Exception as exc:
            print(f"  [error] {url} → {exc}")
            return None


async def download_defillama_tvl() -> None:
    """pull protocol-level daily tvl from defillama free api."""
    print("[defillama] fetching protocol index ...")
    sem = asyncio.Semaphore(CONCURRENT_REQUESTS)

    async with aiohttp.ClientSession() as session:
        proto_list = await _fetch_json(session, DEFILLAMA_PROTOCOLS_URL, sem)
        if not proto_list:
            print("[defillama] failed to fetch protocol list")
            return

        protocols_meta = []
        for p in proto_list:
            protocols_meta.append({
                "slug": p.get("slug", ""),
                "name": p.get("name", ""),
                "category": p.get("category", ""),
                "chain": (
                    p.get("chain", "")
                    if isinstance(p.get("chain"), str)
                    else ",".join(p.get("chains", []))
                ),
                "tvl": p.get("tvl", 0.0),
                "change_1d": p.get("change_1d"),
                "change_7d": p.get("change_7d"),
                "change_1m": p.get("change_1m"),
            })

        meta_df = pl.DataFrame(protocols_meta)
        meta_path = DEFILLAMA_DIR / "protocols_meta.parquet"
        meta_df.write_parquet(meta_path, use_pyarrow=True, compression="zstd")
        print(f"[defillama] wrote {meta_path}  ({len(meta_df)} protocols)")

        top_slugs = (
            meta_df
            .filter(pl.col("tvl").is_not_null() & (pl.col("tvl") > 0))
            .sort("tvl", descending=True)
            .head(300)
            .get_column("slug")
            .to_list()
        )
        print(f"[defillama] pulling daily tvl for top {len(top_slugs)} protocols ...")

        all_tvl_rows: list[dict] = []
        batch_size = CONCURRENT_REQUESTS

        for i in range(0, len(top_slugs), batch_size):
            batch = top_slugs[i : i + batch_size]
            tasks = [
                _fetch_json(
                    session,
                    DEFILLAMA_PROTOCOL_TVL_URL.format(slug=slug),
                    sem,
                )
                for slug in batch
            ]
            results = await asyncio.gather(*tasks)
            for slug, data in zip(batch, results):
                if not data or not isinstance(data, dict):
                    continue
                for point in data.get("tvl", []):
                    ts = point.get("date")
                    val = point.get("totalLiquidityUSD")
                    if ts is not None and val is not None:
                        all_tvl_rows.append({
                            "slug": slug,
                            "timestamp": int(ts),
                            "tvl_usd": float(val),
                        })

            done = min(i + batch_size, len(top_slugs))
            print(f"  [{done}/{len(top_slugs)}] protocols fetched")

        if all_tvl_rows:
            tvl_df = pl.DataFrame(all_tvl_rows)
            tvl_path = DEFILLAMA_DIR / "protocol_tvl_daily.parquet"
            tvl_df.write_parquet(tvl_path, use_pyarrow=True, compression="zstd")
            print(f"[defillama] wrote {tvl_path}  ({len(tvl_df)} rows)")


async def download_defillama_stablecoins() -> None:
    """pull stablecoin mcap + peg deviation histories."""
    print("[stables] fetching stablecoin index ...")
    sem = asyncio.Semaphore(CONCURRENT_REQUESTS)

    async with aiohttp.ClientSession() as session:
        index = await _fetch_json(session, DEFILLAMA_STABLES_URL, sem)
        if not index or "peggedAssets" not in index:
            print("[stables] failed to fetch stablecoin index")
            return

        stables = index["peggedAssets"]
        stable_meta = []
        for s in stables:
            stable_meta.append({
                "id": s.get("id"),
                "name": s.get("name", ""),
                "symbol": s.get("symbol", ""),
                "peg_type": s.get("pegType", ""),
                "peg_mechanism": s.get("pegMechanism", ""),
                "circulating_usd": (
                    s.get("circulating", {}).get("peggedUSD", 0.0)
                    if isinstance(s.get("circulating"), dict)
                    else 0.0
                ),
            })

        meta_df = pl.DataFrame(stable_meta)
        meta_path = STABLES_DIR / "stablecoins_meta.parquet"
        meta_df.write_parquet(meta_path, use_pyarrow=True, compression="zstd")
        print(f"[stables] wrote {meta_path}  ({len(meta_df)} stablecoins)")

        top_ids = (
            meta_df
            .filter(pl.col("circulating_usd") > 1_000_000)
            .sort("circulating_usd", descending=True)
            .head(50)
            .get_column("id")
            .to_list()
        )
        print(f"[stables] pulling history for top {len(top_ids)} stablecoins ...")

        all_rows: list[dict] = []

        for i in range(0, len(top_ids), CONCURRENT_REQUESTS):
            batch = top_ids[i : i + CONCURRENT_REQUESTS]
            tasks = [
                _fetch_json(
                    session,
                    DEFILLAMA_STABLE_HIST_URL.format(id=sid),
                    sem,
                )
                for sid in batch
            ]
            results = await asyncio.gather(*tasks)
            for sid, data in zip(batch, results):
                if not data or not isinstance(data, dict):
                    continue
                symbol = data.get("symbol", "")
                for point in data.get("tokens", []):
                    ts = point.get("date")
                    circ = point.get("circulating", {})
                    price = point.get("prices", {})
                    if ts is not None:
                        all_rows.append({
                            "id": sid,
                            "symbol": symbol,
                            "timestamp": int(ts),
                            "circulating_usd": (
                                circ.get("peggedUSD", 0.0)
                                if isinstance(circ, dict)
                                else 0.0
                            ),
                            "price": (
                                price.get("peggedUSD", 1.0)
                                if isinstance(price, dict)
                                else 1.0
                            ),
                        })

            done = min(i + CONCURRENT_REQUESTS, len(top_ids))
            print(f"  [{done}/{len(top_ids)}] stablecoins fetched")

        if all_rows:
            df = pl.DataFrame(all_rows)
            df = df.with_columns(
                (pl.col("price") - 1.0).abs().alias("peg_deviation")
            )
            hist_path = STABLES_DIR / "stablecoin_history.parquet"
            df.write_parquet(hist_path, use_pyarrow=True, compression="zstd")
            print(f"[stables] wrote {hist_path}  ({len(df)} rows)")


def run_dexposure() -> None:
    """download + parse dexposure dataset."""
    data_dir = clone_dexposure()
    parse_dexposure_snapshots(data_dir)
    copy_dexposure_mappings(data_dir)
    copy_dexposure_network_csvs(data_dir)


def run_defillama() -> None:
    """download defillama tvl + stablecoin data."""
    asyncio.run(download_defillama_tvl())
    asyncio.run(download_defillama_stablecoins())


def summary() -> None:
    """print summary of downloaded files."""
    print("\n" + "=" * 60)
    print("download summary")
    print("=" * 60)
    for folder in (DEXPOSURE_DIR, DEFILLAMA_DIR, STABLES_DIR):
        if not folder.exists():
            continue
        print(f"\n{folder.relative_to(BASE_DIR)}/")
        for f in sorted(folder.iterdir()):
            if f.is_file():
                size_mb = f.stat().st_size / 1e6
                print(f"  {f.name:45s} {size_mb:>8.2f} MB")


def main() -> None:
    t0 = time.time()
    _ensure_dirs()

    choice = sys.argv[1] if len(sys.argv) > 1 else "all"

    if choice in ("all", "dexposure"):
        run_dexposure()

    if choice in ("all", "defillama"):
        run_defillama()

    summary()
    print(f"\ntotal time: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
