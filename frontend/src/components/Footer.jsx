import { useState, useEffect, useRef } from "react";

const InstagramIcon = () => (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="w-5 h-5">
        <rect x="2" y="2" width="20" height="20" rx="5" ry="5" />
        <circle cx="12" cy="12" r="4" />
        <circle cx="17.5" cy="6.5" r="0.5" fill="currentColor" strokeWidth="0" />
    </svg>
);

const LinkedInIcon = () => (
    <svg viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5">
        <path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z" />
        <rect x="2" y="9" width="4" height="12" />
        <circle cx="4" cy="4" r="2" />
    </svg>
);

const DiscordIcon = () => (
    <svg viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5">
        <path d="M20.317 4.37a19.791 19.791 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.864-.608 1.25a18.27 18.27 0 0 0-5.487 0 12.64 12.64 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.736 19.736 0 0 0 3.677 4.37a.07.07 0 0 0-.032.027C.533 9.046-.32 13.58.099 18.057.1 18.08.114 18.103.133 18.117a19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028 14.09 14.09 0 0 0 1.226-1.994.076.076 0 0 0-.041-.106 13.107 13.107 0 0 1-1.872-.892.077.077 0 0 1-.008-.128 10.2 10.2 0 0 0 .372-.292.074.074 0 0 1 .077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 0 1 .078.01c.12.098.246.198.373.292a.077.077 0 0 1-.006.127 12.299 12.299 0 0 1-1.873.892.077.077 0 0 0-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 0 0 .084.028 19.839 19.839 0 0 0 6.002-3.03.077.077 0 0 0 .032-.054c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.03z" />
    </svg>
);

const YouTubeIcon = () => (
    <svg viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5">
        <path d="M22.54 6.42a2.78 2.78 0 0 0-1.95-1.96C18.88 4 12 4 12 4s-6.88 0-8.59.46a2.78 2.78 0 0 0-1.95 1.96A29 29 0 0 0 1 12a29 29 0 0 0 .46 5.58A2.78 2.78 0 0 0 3.41 19.6C5.12 20 12 20 12 20s6.88 0 8.59-.46a2.78 2.78 0 0 0 1.95-1.95A29 29 0 0 0 23 12a29 29 0 0 0-.46-5.58z" />
        <polygon points="9.75,15.02 15.5,12 9.75,8.98 9.75,15.02" fill="black" />
    </svg>
);

const XIcon = () => (
    <svg viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5">
        <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-4.714-6.231-5.401 6.231H2.738l7.73-8.835L1.254 2.25H8.08l4.253 5.622zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
    </svg>
);

export default function Footer() {
    const canvasRef = useRef(null);
    const textWrapperRef = useRef(null);
    const [mouse, setMouse] = useState({ x: -9999, y: -9999 });
    const [isHovering, setIsHovering] = useState(false);

    useEffect(() => {
        const canvas = canvasRef.current;
        if (!canvas) return;
        const ctx = canvas.getContext("2d");
        canvas.width = canvas.offsetWidth;
        canvas.height = canvas.offsetHeight;
        const imageData = ctx.createImageData(canvas.width, canvas.height);
        for (let i = 0; i < imageData.data.length; i += 4) {
            const val = Math.random() * 30;
            imageData.data[i] = val;
            imageData.data[i + 1] = val;
            imageData.data[i + 2] = val;
            imageData.data[i + 3] = 20;
        }
        ctx.putImageData(imageData, 0, 0);
    }, []);

    const handleMouseMove = (e) => {
        const rect = textWrapperRef.current?.getBoundingClientRect();
        if (!rect) return;
        setMouse({
            x: e.clientX - rect.left,
            y: e.clientY - rect.top,
        });
    };

    return (
        <footer
            className="relative bg-black text-white min-h-[50vh] flex flex-col justify-between overflow-hidden"
            style={{ fontFamily: "'DM Sans', 'Helvetica Neue', sans-serif" }}
        >
            {/* Grain overlay */}
            <canvas
                ref={canvasRef}
                className="absolute inset-0 w-full h-full pointer-events-none opacity-40"
                style={{ mixBlendMode: "screen" }}
            />

            {/* Giant outline text with glow hover */}
            <div className="relative flex-grow select-none overflow-hidden flex items-center justify-center pt-8">
                <div
                    ref={textWrapperRef}
                    className="relative cursor-crosshair"
                    onMouseMove={handleMouseMove}
                    onMouseEnter={() => setIsHovering(true)}
                    onMouseLeave={() => {
                        setIsHovering(false);
                        setMouse({ x: -9999, y: -9999 });
                    }}
                >
                    {/* Layer 1 — always visible stroke outline */}
                    <h1
                        className="text-[clamp(80px,16vw,320px)] font-black leading-none"
                        style={{
                            WebkitTextStroke: "2px rgba(255,255,255,0.18)",
                            color: "transparent",
                            letterSpacing: "-0.03em",
                            fontFamily: "'DM Sans', sans-serif",
                            fontWeight: 900,
                            lineHeight: 0.9,
                            userSelect: "none",
                        }}
                    >
                        REDLINE
                    </h1>

                    {/* Layer 2 — glowing fill, clipped to 100px circle around cursor */}
                    <h1
                        className="absolute inset-0 text-[clamp(80px,16vw,320px)] font-black leading-none pointer-events-none"
                        style={{
                            letterSpacing: "-0.03em",
                            fontFamily: "'DM Sans', sans-serif",
                            fontWeight: 900,
                            lineHeight: 0.9,
                            userSelect: "none",
                            /* Radial gradient as text fill — only visible within 100px of cursor */
                            backgroundImage: `radial-gradient(
                                circle 100px at ${mouse.x}px ${mouse.y}px,
                                #06d5fa 0%,
                                #00e5ff 50%,
                                transparent 100%
                            )`,
                            WebkitBackgroundClip: "text",
                            backgroundClip: "text",
                            color: "transparent",
                            WebkitTextStroke: "2px transparent",
                            /* Red glow only when hovering */
                            filter: isHovering
                                ? "drop-shadow(0 0 18px #00e5ff) drop-shadow(0 0 40px #00e5ff) drop-shadow(0 0 80px #00e5ff)"
                                : "none",
                            opacity: isHovering ? 1 : 0,
                            transition: "opacity 0.2s ease, filter 0.2s ease",
                        }}
                    >
                        REDLINE
                    </h1>
                </div>
            </div>

            {/* Bottom bar */}
            <div className="relative border-t border-white/10 mx-8 py-6 flex items-center justify-between z-10">
                <p className="text-white/30 text-[11px] tracking-wide">
                    REDLINE v1.0 — Eisenberg-Noe Contagion Simulation
                </p>
                <p className="text-white/20 text-[11px]">
                    Built for SPIT-Hack 2026 &middot; Team LowerTaperFade
                </p>
            </div>

            <style>{`
                @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;700;900&display=swap');
            `}</style>
        </footer>
    );
}