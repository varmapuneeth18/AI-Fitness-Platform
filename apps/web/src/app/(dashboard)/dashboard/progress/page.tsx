"use client"

import { useCallback, useEffect, useState } from "react"
import Link from "next/link"
import { Bot, Dumbbell, Scale, Trash2, Utensils, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { BarChart, Sparkline, WeightChart, shortDate } from "@/components/charts"
import { useApi } from "@/lib/api"
import { ProgressSummary, localToday } from "@/lib/types"
import { cn } from "@/lib/utils"

const RANGES = [
    { days: 30, label: "30 days" },
    { days: 90, label: "90 days" },
    { days: 365, label: "1 year" },
]

function signed(n: number, digits = 1): string {
    const v = n.toFixed(digits)
    return n > 0 ? `+${v}` : n < 0 ? `−${v.slice(1)}` : v
}

export default function ProgressPage() {
    const { request, ready } = useApi()
    const [days, setDays] = useState(30)
    const [data, setData] = useState<ProgressSummary | null>(null)
    const [weight, setWeight] = useState("")
    const [error, setError] = useState<string | null>(null)

    const load = useCallback(
        () => request<ProgressSummary>(`/progress/summary?today=${localToday()}&days=${days}`).then(setData),
        [request, days],
    )

    useEffect(() => {
        if (ready) load().catch((e: Error) => setError(e.message))
    }, [ready, load])

    const logWeight = async (e: React.FormEvent) => {
        e.preventDefault()
        const kg = Number(weight)
        if (!kg) return
        try {
            await request("/body/weight", { method: "POST", body: JSON.stringify({ weight_kg: kg, date: localToday() }) })
            setWeight("")
            await load()
        } catch (err) {
            setError((err as Error).message)
        }
    }

    const deleteWeight = async (id: number) => {
        try {
            await request(`/body/weight/${id}`, { method: "DELETE" })
            await load()
        } catch (err) {
            setError((err as Error).message)
        }
    }

    const start = data?.daily_food[0]?.date ?? localToday()
    // Long ranges are easier to read as weekly averages than as 365 thin bars.
    const calorieBars = !data ? [] : days <= 30
        ? data.daily_food.map(d => ({ key: d.date, label: shortDate(d.date), value: d.calories }))
        : weeklyAverages(data.daily_food)
    const loggedDays = data?.daily_food.filter(d => d.calories !== null) ?? []
    const avgCalories = loggedDays.length ? Math.round(loggedDays.reduce((s, d) => s + (d.calories ?? 0), 0) / loggedDays.length) : null
    const avgProtein = loggedDays.length ? Math.round(loggedDays.reduce((s, d) => s + (d.protein ?? 0), 0) / loggedDays.length) : null

    return (
        <div className="p-4 md:p-8 space-y-6 bg-[#0a0a0a] min-h-screen text-white">
            <div className="flex flex-wrap items-center justify-between gap-4">
                <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight">Progress</h1>
                <div className="flex gap-1 rounded-xl border border-white/10 bg-white/5 p-1" role="group" aria-label="Time range">
                    {RANGES.map(r => (
                        <button key={r.days} onClick={() => setDays(r.days)} aria-pressed={days === r.days}
                            className={cn("rounded-lg px-3 py-1.5 text-sm", days === r.days ? "bg-blue-600 text-white" : "text-gray-400 hover:text-white")}>
                            {r.label}
                        </button>
                    ))}
                </div>
            </div>

            {error && (
                <div role="alert" className="flex items-start justify-between gap-4 rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-200">
                    {error}
                    <button aria-label="Dismiss" onClick={() => setError(null)}><X className="h-4 w-4" /></button>
                </div>
            )}

            <Link href="/dashboard/coach" className="flex items-center gap-3 rounded-2xl border border-blue-500/20 bg-blue-500/5 p-4 text-sm hover:bg-blue-500/10">
                <Bot className="h-5 w-5 text-blue-400 shrink-0" />
                <span>Want a read on these numbers? Ask your coach for a weekly review: it sees the same data.</span>
            </Link>

            <div className="grid gap-6 xl:grid-cols-2">
                {/* Weight */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader className="flex flex-row items-start justify-between gap-4">
                        <div>
                            <CardTitle className="text-white text-lg flex items-center gap-2"><Scale className="h-5 w-5 text-gray-400" /> Body weight</CardTitle>
                            <p className="text-sm text-gray-400 mt-1">
                                {data?.weight.latest ? <>
                                    <strong className="text-white text-2xl">{data.weight.latest.weight_kg} kg</strong>
                                    {data.weight.change_kg !== null && <> · {signed(data.weight.change_kg)} kg over {days} days (7-day average)</>}
                                </> : "No weigh-ins yet."}
                            </p>
                        </div>
                        <form onSubmit={logWeight} className="flex gap-2 shrink-0">
                            <Input type="number" inputMode="decimal" step="0.1" min={25} max={400} placeholder="kg" aria-label="Today's weight in kg"
                                value={weight} onChange={e => setWeight(e.target.value)} className="w-20 bg-black/40 border-white/10" />
                            <Button type="submit" size="sm" className="bg-blue-600 hover:bg-blue-500 h-10">Log</Button>
                        </form>
                    </CardHeader>
                    <CardContent>
                        {data && data.weight.points.length > 0 ? (
                            <>
                                <WeightChart points={data.weight.points} start={start} end={data.today} />
                                <ul className="mt-3 divide-y divide-white/5 text-sm">
                                    {[...data.weight.points].reverse().slice(0, 5).map(p => (
                                        <li key={p.id} className="flex items-center justify-between py-1.5">
                                            <span className="text-gray-400">{shortDate(p.date)}</span>
                                            <span className="flex items-center gap-2">{p.weight_kg} kg
                                                <button onClick={() => deleteWeight(p.id)} aria-label={`Delete weigh-in on ${shortDate(p.date)}`}
                                                    className="text-gray-500 hover:text-red-400"><Trash2 className="h-3.5 w-3.5" /></button>
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                            </>
                        ) : (
                            <p className="text-sm text-gray-500 py-8 text-center">Log your weight a few times a week to see a trend. Daily swings of 1–2 kg are normal water changes; the 7-day average is what matters.</p>
                        )}
                    </CardContent>
                </Card>

                {/* Calories */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader>
                        <CardTitle className="text-white text-lg flex items-center gap-2"><Utensils className="h-5 w-5 text-gray-400" /> Calories</CardTitle>
                        <p className="text-sm text-gray-400">
                            {avgCalories !== null ? <>
                                <strong className="text-white text-2xl">{avgCalories.toLocaleString()}</strong> kcal a day on average
                                {data?.targets.calories ? <> (target {data.targets.calories.toLocaleString()})</> : null}
                                {avgProtein !== null && <> · {avgProtein} g protein{data?.targets.protein_g ? ` of ${data.targets.protein_g}` : ""}</>}
                                {" "}· {loggedDays.length} of {days} days logged
                            </> : "Nothing logged in this period yet."}
                        </p>
                    </CardHeader>
                    <CardContent>
                        {loggedDays.length > 0 ? (
                            <BarChart bars={calorieBars} target={data?.targets.calories} targetLabel="Target" unit="kcal"
                                format={v => Math.round(v).toLocaleString()} />
                        ) : (
                            <p className="text-sm text-gray-500 py-8 text-center">
                                <Link href="/dashboard/nutrition" className="text-blue-400 underline">Log your food</Link> to see your intake against your target.
                            </p>
                        )}
                    </CardContent>
                </Card>

                {/* Training */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader>
                        <CardTitle className="text-white text-lg flex items-center gap-2"><Dumbbell className="h-5 w-5 text-gray-400" /> Training volume per week</CardTitle>
                        <p className="text-sm text-gray-400">
                            {data && data.weekly_workouts.length > 0
                                ? <>{workoutCount(data)} workout{workoutCount(data) === 1 ? "" : "s"} in {days} days. Volume is weight × reps, summed.</>
                                : "No workouts in this period yet."}
                        </p>
                    </CardHeader>
                    <CardContent>
                        {data && data.weekly_workouts.length > 0 ? (
                            <BarChart unit="kg volume"
                                bars={data.weekly_workouts.map(w => ({ key: w.week_start, label: `Wk of ${shortDate(w.week_start)}`, value: w.volume_kg }))}
                                format={v => v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(Math.round(v))} />
                        ) : (
                            <p className="text-sm text-gray-500 py-8 text-center">
                                <Link href="/dashboard/workouts" className="text-blue-400 underline">Log a workout</Link> to track your training.
                            </p>
                        )}
                    </CardContent>
                </Card>

                {/* Lifts */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader>
                        <CardTitle className="text-white text-lg">Strength: estimated 1-rep max</CardTitle>
                        <p className="text-sm text-gray-400">Your most-trained lifts. Estimated from your best set each session (Epley formula).</p>
                    </CardHeader>
                    <CardContent>
                        {data && data.lifts.length > 0 ? (
                            <table className="w-full text-sm">
                                <thead>
                                    <tr className="text-left text-xs text-gray-500">
                                        <th className="pb-2 font-medium">Lift</th>
                                        <th className="pb-2 font-medium">Best</th>
                                        <th className="pb-2 font-medium">{days} days</th>
                                        <th className="pb-2 font-medium"><span className="sr-only">Trend</span></th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y divide-white/5">
                                    {data.lifts.map(l => (
                                        <tr key={l.exercise_id}>
                                            <td className="py-2 pr-2">{l.name}</td>
                                            <td className="py-2 pr-2 whitespace-nowrap"><strong>{l.best_e1rm} kg</strong> <span className="text-gray-500 text-xs">{shortDate(l.best_date)}</span></td>
                                            <td className="py-2 pr-2 whitespace-nowrap text-gray-300">{l.change_e1rm !== null ? `${signed(l.change_e1rm)} kg` : "—"}</td>
                                            <td className="py-2"><Sparkline values={l.history.map(h => h.e1rm)} /></td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        ) : (
                            <p className="text-sm text-gray-500 py-8 text-center">Lifts appear here once you log sets with weight.</p>
                        )}
                    </CardContent>
                </Card>
            </div>
        </div>
    )
}

function workoutCount(data: ProgressSummary): number {
    return data.weekly_workouts.reduce((s, w) => s + w.workouts, 0)
}

/** Average calories per logged day, by week (Monday start). Weeks with nothing logged stay empty. */
function weeklyAverages(daily: ProgressSummary["daily_food"]) {
    const weeks = new Map<string, number[]>()
    for (const d of daily) {
        const [y, m, day] = d.date.split("-").map(Number)
        const dt = new Date(y, m - 1, day)
        dt.setDate(dt.getDate() - ((dt.getDay() + 6) % 7))
        const key = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`
        if (!weeks.has(key)) weeks.set(key, [])
        if (d.calories !== null) weeks.get(key)!.push(d.calories)
    }
    return [...weeks.entries()].map(([key, vals]) => ({
        key,
        label: `Wk of ${shortDate(key)}`,
        value: vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null,
    }))
}
