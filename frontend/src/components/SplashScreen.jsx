import { motion } from "framer-motion";

export default function SplashScreen() {
  return (
    <motion.div
      initial={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 1, ease: "easeInOut" }}
      className="fixed inset-0 z-[100] flex flex-col items-center justify-center bg-black"
    >
      {/* Centered Logo/Branding */}
      <motion.div
        initial={{ scale: 0.8, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ duration: 1.5, ease: "easeOut" }}
        className="text-center"
      >
        <h1 className="text-6xl font-black tracking-tighter text-white mb-2" 
            style={{ fontFamily: "'Space Grotesk', sans-serif" }}>
          REDLINE
        </h1>
        <p className="text-stability-green font-mono text-xs tracking-widest uppercase">
          DeFi Systemic Risk Engine
        </p>
      </motion.div>

      {/* Loading Progress Bar */}
      <div className="absolute bottom-20 w-48 h-1 bg-white/5 rounded-full overflow-hidden">
        <motion.div
          initial={{ width: "0%" }}
          animate={{ width: "100%" }}
          transition={{ duration: 5, ease: "linear" }}
          className="h-full bg-stability-green"
        />
      </div>
    </motion.div>
  );
}