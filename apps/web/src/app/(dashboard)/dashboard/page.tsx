"use client"

import { useEffect, useState } from "react"
import Link from "next/link"
import { ArrowRight, Bot, CheckCircle2, Dumbbell, Flame, Scale, Utensils } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Sparkline } from "@/components/charts"
import { useApi } from "@/lib/api"
import { GOAL_LABELS, Profile, ProgressSummary, localToday } from "@/lib/types"

function greeting(): string {
    const h = new Date().getHours()
    return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening"
}

function Macro({ label, value, target, color }: { label: string; value: number; target?: number; color: string }) {
    const pct = target ? Math.min(100, (value / target) * 100) : 0
    return (
        <div>
            <div className="flex justify-between text-xs text-gray-400">
                <span>{label}</span>
                <span className="text-gray-300">{Math.round(value)}{target ? ` / ${target}` : ""} g</span>
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-white/10">
                <div className={`h-1.5 rounded-full ${color}`} style={{ width: `${pct}%` }} />
            </div>
        </div>
    )
}

function Compare({ now, before, unit }: { now: number; before: number; unit: string }) {
    if (before === 0 && now === 0) return null
    const diff = now - before
    return <span className="text-xs text-gray-500">{diff === 0 ? "same as" : `${diff > 0 ? "+" : "−"}${Math.abs(Math.round(diff))} ${unit} vs`} last week</span>
}

export default function DashboardPage() {
    const { request, ready } = useApi()
    const [data, setData] = useState<ProgressSummary | null>(null)
    const [profile, setProfile] = useState<Profile | null>(null)
    const [error, setError] = useState<string | null>(null)

    useEffect(() => {
        if (!ready) return
        request<ProgressSummary>(`/progress/summary?today=${localToday()}&days=30`).then(setData).catch((e: Error) => setError(e.message))
        request<Profile>("/profile").then(setProfile).catch(() => { })
    }, [ready, request])

    const food = data?.food_today
    const t = data?.targets ?? {}
    const left = food?.remaining.calories
    const firstName = profile?.full_name?.split(" ")[0]
    const week = data?.this_week
    const lastWeek = data?.last_week
    const workout = data?.planned_workout

    return (
        <div className="p-4 md:p-8 space-y-6 bg-[#0a0a0a] min-h-screen text-white">
            <div>
                <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight">{greeting()}{firstName ? `, ${firstName}` : ""}</h1>
                <p className="text-gray-500 text-sm mt-1">
                    {new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}
                    {data?.goal ? ` · Goal: ${GOAL_LABELS[data.goal]}` : ""}
                </p>
            </div>

            {error && <p role="alert" className="text-sm text-red-400">{error}</p>}

            {data && !data.profile_complete && (
                <Link href="/dashboard/profile" className="flex items-center justify-between gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-100 hover:bg-amber-500/15">
                    Finish your profile (age, height, weight, sex) to get your daily calorie and protein targets.
                    <ArrowRight className="h-4 w-4 shrink-0" />
                </Link>
            )}

            <div className="grid gap-6 lg:grid-cols-3">
                {/* Today: food */}
                <Card className="bg-white/5 border-white/10 lg:col-span-2">
                    <CardHeader className="flex flex-row items-center justify-between">
                        <CardTitle className="text-white text-lg flex items-center gap-2"><Utensils className="h-5 w-5 text-gray-400" /> Today</CardTitle>
                        <Link href="/dashboard/nutrition" className="text-sm text-blue-400 hover:underline">Log food</Link>
                    </CardHeader>
                    <CardContent className="grid gap-6 sm:grid-cols-[auto_1fr] sm:items-center">
                        <div className="sm:pr-8 sm:border-r sm:border-white/10">
                            <div className="text-xs uppercase tracking-wider text-gray-400">Calories left</div>
                            <div className={`text-5xl font-black ${left !== undefined && left < 0 ? "text-amber-400" : ""}`}>
                                {left !== undefined ? Math.round(left).toLocaleString() : food ? Math.round(food.totals.calories).toLocaleString() : "—"}
                            </div>
                            <div className="text-xs text-gray-500">
                                {left !== undefined
                                    ? `${t.calories?.toLocaleString()} goal − ${Math.round(food?.totals.calories ?? 0).toLocaleString()} eaten`
                                    : "kcal eaten"}
                            </div>
                        </div>
                        <div className="grid gap-3">
                            <Macro label="Protein" value={food?.totals.protein ?? 0} target={t.protein_g} color="bg-blue-500" />
                            <Macro label="Carbs" value={food?.totals.carbs ?? 0} target={t.carbs_g} color="bg-emerald-500" />
                            <Macro label="Fat" value={food?.totals.fat ?? 0} target={t.fat_g} color="bg-orange-500" />
                        </div>
                    </CardContent>
                </Card>

                {/* Next workout */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader className="flex flex-row items-center justify-between">
                        <CardTitle className="text-white text-lg flex items-center gap-2"><Dumbbell className="h-5 w-5 text-gray-400" /> Workout</CardTitle>
                        <Link href="/dashboard/workouts" className="text-sm text-blue-400 hover:underline">Open</Link>
                    </CardHeader>
                    <CardContent className="space-y-2 text-sm">
                        {!data ? null : workout ? (
                            <>
                                <div className="flex items-center gap-2 font-semibold text-base">
                                    {workout.completed_today && <CheckCircle2 className="h-5 w-5 text-emerald-400" />}
                                    {workout.session_name}
                                </div>
                                <p className="text-gray-400">
                                    {workout.completed_today ? "Done for today. Nice work." : `${workout.exercises.length} exercises: ${workout.exercises.map(e => e.name).slice(0, 3).join(", ")}${workout.exercises.length > 3 ? "…" : ""}`}
                                </p>
                            </>
                        ) : (
                            <p className="text-gray-400">No plan yet. <Link href="/dashboard/workouts" className="text-blue-400 underline">Pick one</Link> or just log what you did.</p>
                        )}
                    </CardContent>
                </Card>

                {/* This week */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader><CardTitle className="text-white text-lg flex items-center gap-2"><Flame className="h-5 w-5 text-gray-400" /> Last 7 days</CardTitle></CardHeader>
                    <CardContent className="space-y-3 text-sm">
                        {week && lastWeek && (
                            <>
                                <div className="flex items-baseline justify-between gap-2">
                                    <span className="text-gray-400">Workouts</span>
                                    <span className="text-right"><strong className="text-lg">{week.workouts}</strong> <Compare now={week.workouts} before={lastWeek.workouts} unit="" /></span>
                                </div>
                                <div className="flex items-baseline justify-between gap-2">
                                    <span className="text-gray-400">Avg calories</span>
                                    <span><strong className="text-lg">{week.avg_calories?.toLocaleString() ?? "—"}</strong>{t.calories ? <span className="text-xs text-gray-500"> / {t.calories.toLocaleString()}</span> : null}</span>
                                </div>
                                <div className="flex items-baseline justify-between gap-2">
                                    <span className="text-gray-400">Avg protein</span>
                                    <span><strong className="text-lg">{week.avg_protein ?? "—"}</strong> g{t.protein_g ? <span className="text-xs text-gray-500"> / {t.protein_g}</span> : null}</span>
                                </div>
                                <div className="flex items-baseline justify-between gap-2">
                                    <span className="text-gray-400">Food logging streak</span>
                                    <span><strong className="text-lg">{data?.logging_streak ?? 0}</strong> day{data?.logging_streak === 1 ? "" : "s"}</span>
                                </div>
                            </>
                        )}
                    </CardContent>
                </Card>

                {/* Weight */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader className="flex flex-row items-center justify-between">
                        <CardTitle className="text-white text-lg flex items-center gap-2"><Scale className="h-5 w-5 text-gray-400" /> Weight</CardTitle>
                        <Link href="/dashboard/progress" className="text-sm text-blue-400 hover:underline">Progress</Link>
                    </CardHeader>
                    <CardContent className="text-sm space-y-2">
                        {data?.weight.latest ? (
                            <>
                                <div><strong className="text-3xl">{data.weight.latest.weight_kg}</strong> kg</div>
                                <div className="flex items-center justify-between">
                                    <span className="text-gray-400">
                                        {data.weight.change_kg !== null ? `${data.weight.change_kg > 0 ? "+" : ""}${data.weight.change_kg} kg in 30 days` : "Log a few more weigh-ins for a trend"}
                                    </span>
                                    <Sparkline values={data.weight.points.map(p => p.trend_kg)} />
                                </div>
                            </>
                        ) : (
                            <p className="text-gray-400">No weigh-ins yet. <Link href="/dashboard/progress" className="text-blue-400 underline">Log your weight</Link>.</p>
                        )}
                    </CardContent>
                </Card>

                {/* Coach */}
                <Link href="/dashboard/coach" className="rounded-xl border border-blue-500/20 bg-blue-500/5 p-6 hover:bg-blue-500/10 flex flex-col justify-between gap-3">
                    <div className="flex items-center gap-2 font-semibold text-lg"><Bot className="h-5 w-5 text-blue-400" /> Ask your coach</div>
                    <p className="text-sm text-gray-400">
                        &ldquo;What should I eat for dinner?&rdquo; &middot; &ldquo;Log 3 eggs for breakfast&rdquo; &middot; send a photo of your meal.
                    </p>
                    <span className="text-sm text-blue-400 inline-flex items-center gap-1">Open chat <ArrowRight className="h-4 w-4" /></span>
                </Link>
            </div>

            {data && data.recent_workouts.length > 0 && (
                <Card className="bg-white/5 border-white/10">
                    <CardHeader><CardTitle className="text-white text-lg">Recent workouts</CardTitle></CardHeader>
                    <CardContent>
                        <ul className="divide-y divide-white/5 text-sm">
                            {data.recent_workouts.map(w => (
                                <li key={w.id} className="flex items-center justify-between py-2">
                                    <span>{w.name} <span className="text-gray-500">· {new Date(w.date + "T12:00:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })}</span></span>
                                    <span className="text-gray-400">{w.total_sets} sets · {Math.round(w.volume_kg).toLocaleString()} kg</span>
                                </li>
                            ))}
                        </ul>
                    </CardContent>
                </Card>
            )}
        </div>
    )
}
