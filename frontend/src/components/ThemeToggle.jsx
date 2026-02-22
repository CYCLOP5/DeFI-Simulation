import { motion } from "framer-motion";
import { Sun, Moon } from "lucide-react";
import { useTheme } from "../contexts/ThemeContext";

export default function ThemeToggle() {
    const { theme, toggleTheme } = useTheme();
    const isDark = theme === "dark";

    return (
        <button
            onClick={toggleTheme}
            aria-label={`Switch to ${isDark ? "light" : "dark"} mode`}
            className="relative flex h-8 w-8 items-center justify-center rounded-lg
        bg-white/[0.06] border border-white/[0.08] hover:bg-white/[0.12]
        transition-all duration-300 group"
        >
            <motion.div
                key={theme}
                initial={{ scale: 0, rotate: -90, opacity: 0 }}
                animate={{ scale: 1, rotate: 0, opacity: 1 }}
                exit={{ scale: 0, rotate: 90, opacity: 0 }}
                transition={{ duration: 0.3, type: "spring", stiffness: 200, damping: 15 }}
            >
                {isDark ? (
                    <Sun className="h-4 w-4 text-amber-warn group-hover:text-amber-300 transition-colors" />
                ) : (
                    <Moon className="h-4 w-4 text-neon-purple group-hover:text-purple-400 transition-colors" />
                )}
            </motion.div>
        </button>
    );
}
