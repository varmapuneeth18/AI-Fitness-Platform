"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { cn } from "@/lib/utils"
import { Activity, Bot, LayoutDashboard, Utensils, User, TrendingUp, Zap } from "lucide-react"
import { motion } from "framer-motion"

// Plain labels: people should know what each page is without guessing.
export const ROUTES = [
    { label: "Overview", icon: LayoutDashboard, href: "/dashboard" },
    { label: "Workouts", icon: Activity, href: "/dashboard/workouts" },
    { label: "Food", icon: Utensils, href: "/dashboard/nutrition" },
    { label: "Coach", icon: Bot, href: "/dashboard/coach" },
    { label: "Progress", icon: TrendingUp, href: "/dashboard/progress" },
    { label: "Profile", icon: User, href: "/dashboard/profile" },
]

type SidebarProps = React.HTMLAttributes<HTMLDivElement>

export function Sidebar({ className }: SidebarProps) {
    const pathname = usePathname()

    const routes = ROUTES

    return (
        <div className={cn("flex flex-col h-full bg-[#050505] border-r border-white/5 pt-10", className)}>
            <div className="px-10 mb-16">
                <Link href="/dashboard" className="flex items-center gap-4 group">
                    <div className="bg-orange-600 p-2.5 rounded-full">
                        <Zap className="h-4 w-4 text-white fill-white" />
                    </div>
                    <span className="text-2xl font-black tracking-[-0.08em] uppercase italic text-white leading-none">
                        FORGE
                    </span>
                </Link>
            </div>

            <div className="flex-1 px-4 space-y-2">
                {routes.map((route) => (
                    <Link
                        key={route.href}
                        href={route.href}
                        className={cn(
                            "group flex items-center gap-4 px-5 py-4 w-full rounded-2xl transition-all duration-300 relative overflow-hidden",
                            pathname === route.href
                                ? "text-white bg-white/[0.03] border border-white/5"
                                : "text-gray-500 hover:text-white hover:bg-white/[0.01]"
                        )}
                    >
                        {pathname === route.href && (
                            <motion.div
                                layoutId="sidebar-active"
                                className="absolute left-0 w-1 h-6 bg-orange-500 rounded-full"
                            />
                        )}
                        <route.icon className={cn(
                            "h-5 w-5 transition-all duration-300",
                            pathname === route.href ? "text-orange-500" : "group-hover:text-orange-400 group-hover:scale-110"
                        )} />
                        <span className="text-[11px] font-black uppercase tracking-[0.2em]">
                            {route.label}
                        </span>
                    </Link>
                ))}
            </div>

        </div>
    )
}

/** Bottom tab bar for phones, where the sidebar is hidden. */
export function MobileNav() {
    const pathname = usePathname()
    return (
        <nav aria-label="Main" className="md:hidden fixed bottom-0 inset-x-0 z-[80] bg-[#050505]/95 backdrop-blur border-t border-white/10 pb-[env(safe-area-inset-bottom)]">
            <ul className="grid grid-cols-6">
                {ROUTES.map((route) => {
                    const active = pathname === route.href
                    return (
                        <li key={route.href}>
                            <Link href={route.href} aria-current={active ? "page" : undefined}
                                className={cn("flex flex-col items-center gap-1 py-2 text-[10px] font-semibold",
                                    active ? "text-orange-500" : "text-gray-400")}>
                                <route.icon className="h-5 w-5" />
                                {route.label}
                            </Link>
                        </li>
                    )
                })}
            </ul>
        </nav>
    )
}
