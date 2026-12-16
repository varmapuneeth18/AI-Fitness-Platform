"use client"

import { useCallback, useEffect, useState } from "react"
import { CheckCircle2, Dumbbell, Play, Plus, Trash2, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { useApi } from "@/lib/api"
import { SetEntry, TodayWorkout, WorkoutSession, localToday } from "@/lib/types"

type Template = { id: number; name: string; description: string | null; sessions: string[] }
type SetDraft = { weight: string; reps: string }

const inputClass =
    "w-full bg-black/40 border border-white/10 p-3 rounded-lg focus:ring-1 focus:ring-blue-500 outline-none text-white font-mono"

function formatSets(sets: SetEntry[]): string {
    return sets.map((s) => (s.weight ? `${s.weight}×${s.reps}` : `${s.reps} reps`)).join(", ")
}

export default function WorkoutsPage() {
    const { request, ready } = useApi()
    const [today, setToday] = useState<TodayWorkout | null>(null)
    const [templates, setTemplates] = useState<Template[]>([])
    const [history, setHistory] = useState<WorkoutSession[]>([])
    const [loading, setLoading] = useState(true)
    const [logging, setLogging] = useState(false)
    const [drafts, setDrafts] = useState<Record<number, SetDraft[]>>({})
    const [saving, setSaving] = useState(false)
    const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null)

    const load = useCallback(async () => {
        const [t, h] = await Promise.all([
            request<TodayWorkout | null>(`/workouts/today?date=${localToday()}`),
            request<WorkoutSession[]>("/workouts/history?limit=10"),
        ])
        setToday(t)
        setHistory(h)
        if (!t) setTemplates(await request<Template[]>("/workouts/templates"))
    }, [request])

    useEffect(() => {
        if (!ready) return
        load().catch((e) => setMessage({ kind: "error", text: e.message })).finally(() => setLoading(false))
    }, [ready, load])

    const startPlan = async (templateId: number) => {
        try {
            await request("/workouts/plan", { method: "POST", body: JSON.stringify({ template_id: templateId }) })
            await load()
        } catch (e) {
            setMessage({ kind: "error", text: (e as Error).message })
        }
    }

    const beginLogging = () => {
        if (!today) return
        // One row per set done last time (at least one), left empty: last time's numbers show as placeholders.
        const initial: Record<number, SetDraft[]> = {}
        today.exercises.forEach((ex) => {
            const n = Math.max(ex.last_time?.sets.length ?? 0, 1)
            initial[ex.id] = Array.from({ length: n }, () => ({ weight: "", reps: "" }))
        })
        setDrafts(initial)
        setLogging(true)
        setMessage(null)
    }

    const updateSet = (exId: number, idx: number, field: keyof SetDraft, value: string) => {
        setDrafts((d) => ({ ...d, [exId]: d[exId].map((s, i) => (i === idx ? { ...s, [field]: value } : s)) }))
    }

    const addSet = (exId: number) => {
        setDrafts((d) => {
            const sets = d[exId]
            const last = sets[sets.length - 1]
            return { ...d, [exId]: [...sets, { ...last }] }
        })
    }

    const removeSet = (exId: number, idx: number) => {
        setDrafts((d) => ({ ...d, [exId]: d[exId].length > 1 ? d[exId].filter((_, i) => i !== idx) : d[exId] }))
    }

    const finish = async () => {
        if (!today) return
        const logs = Object.entries(drafts)
            .map(([id, sets]) => ({
                exercise_id: Number(id),
                sets: sets
                    .filter((s) => Number(s.reps) > 0)
                    .map((s) => ({ weight: Number(s.weight) || 0, reps: Math.round(Number(s.reps)) })),
            }))
            .filter((l) => l.sets.length > 0)
        if (logs.length === 0) {
            setMessage({ kind: "error", text: "Enter reps for at least one set." })
            return
        }
        setSaving(true)
        try {
            await request("/workouts/log", {
                method: "POST",
                body: JSON.stringify({ template_session_index: today.template_session_index, date: localToday(), logs }),
            })
            setLogging(false)
            setMessage({ kind: "ok", text: "Workout saved." })
            await load()
        } catch (e) {
            setMessage({ kind: "error", text: (e as Error).message })
        } finally {
            setSaving(false)
        }
    }

    const deleteSession = async (id: number) => {
        if (!window.confirm("Delete this workout? This can't be undone.")) return
        try {
            await request(`/workouts/sessions/${id}`, { method: "DELETE" })
            await load()
        } catch (e) {
            setMessage({ kind: "error", text: (e as Error).message })
        }
    }

    if (loading) {
        return (
            <div className="flex items-center justify-center min-h-[400px]">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500" />
            </div>
        )
    }

    return (
        <div className="p-4 md:p-8 space-y-6 bg-[#0a0a0a] min-h-screen text-white">
            <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight flex items-center gap-3">
                <Dumbbell className="h-8 w-8 text-blue-500" /> Workouts
            </h1>

            {message && (
                <div role={message.kind === "error" ? "alert" : "status"}
                    className={`flex items-start justify-between gap-4 rounded-xl border p-3 text-sm ${message.kind === "error"
                        ? "border-red-500/30 bg-red-500/10 text-red-200" : "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"}`}>
                    {message.text}
                    <button aria-label="Dismiss" onClick={() => setMessage(null)}><X className="h-4 w-4" /></button>
                </div>
            )}

            <div className="grid gap-6 lg:grid-cols-3">
                <div className="lg:col-span-2 space-y-6">
                    {!today ? (
                        <Card className="bg-white/5 border-white/10">
                            <CardHeader>
                                <CardTitle className="text-white">Pick a plan</CardTitle>
                                <CardDescription>Choose a routine to start with. You can change it later.</CardDescription>
                            </CardHeader>
                            <CardContent className="space-y-3">
                                {templates.length === 0 && <p className="text-sm text-gray-400">No plans available yet.</p>}
                                {templates.map((t) => (
                                    <div key={t.id} className="flex items-center justify-between gap-4 rounded-xl border border-white/10 p-4">
                                        <div>
                                            <div className="font-semibold">{t.name}</div>
                                            <div className="text-xs text-gray-400">{t.description || t.sessions.join(" / ")}</div>
                                        </div>
                                        <Button onClick={() => startPlan(t.id)} className="bg-blue-600 hover:bg-blue-500">Start</Button>
                                    </div>
                                ))}
                            </CardContent>
                        </Card>
                    ) : (
                        <Card className={`bg-white/5 border-white/10 ${logging ? "ring-2 ring-blue-500/50" : ""}`}>
                            <CardHeader className="flex flex-row items-start justify-between gap-4">
                                <div>
                                    <CardTitle className="text-white text-2xl">{today.session_name}</CardTitle>
                                    <CardDescription>
                                        {today.completed_today ? "Done for today. Nice work." : logging ? "Log each set as you go." : "Up next in your plan"}
                                    </CardDescription>
                                </div>
                                {today.completed_today ? (
                                    <CheckCircle2 className="h-8 w-8 text-emerald-400 shrink-0" />
                                ) : !logging && (
                                    <Button onClick={beginLogging} className="bg-blue-600 hover:bg-blue-500">
                                        <Play className="mr-2 h-4 w-4" /> Start
                                    </Button>
                                )}
                            </CardHeader>
                            <CardContent className="space-y-6">
                                {!logging ? (
                                    <ul className="space-y-3">
                                        {today.exercises.map((ex, i) => (
                                            <li key={ex.id} className="flex items-center gap-4 rounded-xl border border-white/10 p-4">
                                                <span className="h-8 w-8 rounded-full bg-blue-500/10 text-blue-300 flex items-center justify-center text-sm font-bold">{i + 1}</span>
                                                <div className="min-w-0">
                                                    <div className="font-semibold">{ex.name}</div>
                                                    <div className="text-xs text-gray-400">
                                                        Target {ex.target}
                                                        {ex.last_time ? ` · Last time: ${formatSets(ex.last_time.sets)}` : ""}
                                                    </div>
                                                </div>
                                            </li>
                                        ))}
                                        {today.unresolved_exercises.length > 0 && (
                                            <li className="text-xs text-amber-300">
                                                Not in the exercise library yet: {today.unresolved_exercises.join(", ")}
                                            </li>
                                        )}
                                    </ul>
                                ) : (
                                    <div className="space-y-8">
                                        {today.exercises.map((ex) => (
                                            <div key={ex.id} className="space-y-3">
                                                <div>
                                                    <h3 className="font-bold text-lg">{ex.name}</h3>
                                                    <p className="text-xs text-gray-400">
                                                        Target {ex.target}{ex.last_time ? ` · Last time: ${formatSets(ex.last_time.sets)}` : ""}
                                                    </p>
                                                </div>
                                                {drafts[ex.id]?.map((set, idx) => {
                                                    const prev = ex.last_time?.sets[idx]
                                                    return (
                                                        <div key={idx} className="flex items-end gap-3">
                                                            <span className="pb-3 text-xs font-bold text-gray-500 w-10">Set {idx + 1}</span>
                                                            <label className="flex-1 space-y-1">
                                                                <span className="text-[10px] uppercase font-bold text-gray-500">Weight (kg)</span>
                                                                <input type="number" inputMode="decimal" min={0} step="0.5" className={inputClass}
                                                                    placeholder={prev ? String(prev.weight) : "0"} value={set.weight}
                                                                    onChange={(e) => updateSet(ex.id, idx, "weight", e.target.value)} />
                                                            </label>
                                                            <label className="flex-1 space-y-1">
                                                                <span className="text-[10px] uppercase font-bold text-gray-500">Reps</span>
                                                                <input type="number" inputMode="numeric" min={0} className={inputClass}
                                                                    placeholder={prev ? String(prev.reps) : "0"} value={set.reps}
                                                                    onChange={(e) => updateSet(ex.id, idx, "reps", e.target.value)} />
                                                            </label>
                                                            <Button size="icon" variant="ghost" aria-label={`Remove set ${idx + 1}`}
                                                                disabled={drafts[ex.id].length === 1} onClick={() => removeSet(ex.id, idx)}>
                                                                <X className="h-4 w-4 text-gray-400" />
                                                            </Button>
                                                        </div>
                                                    )
                                                })}
                                                <Button variant="ghost" size="sm" onClick={() => addSet(ex.id)} className="text-blue-400">
                                                    <Plus className="h-4 w-4" /> Add set
                                                </Button>
                                            </div>
                                        ))}
                                        <div className="pt-6 border-t border-white/10 flex gap-4">
                                            <Button onClick={finish} disabled={saving} className="flex-1 bg-blue-600 hover:bg-blue-500 py-6 font-bold">
                                                {saving ? "Saving..." : "Finish workout"}
                                            </Button>
                                            <Button variant="ghost" onClick={() => setLogging(false)} className="text-gray-400">Discard</Button>
                                        </div>
                                    </div>
                                )}
                            </CardContent>
                        </Card>
                    )}
                </div>

                <Card className="bg-white/5 border-white/10 h-fit">
                    <CardHeader>
                        <CardTitle className="text-white text-lg">Recent workouts</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-3">
                        {history.length === 0 && <p className="text-sm text-gray-400">Your logged workouts will show up here.</p>}
                        {history.map((s) => (
                            <div key={s.id} className="rounded-xl border border-white/10 p-3">
                                <div className="flex items-start justify-between gap-2">
                                    <div>
                                        <div className="font-semibold">{s.name}</div>
                                        <div className="text-xs text-gray-400">
                                            {new Date(s.date + "T12:00:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })}
                                            {" · "}{s.total_sets} sets · {Math.round(s.volume_kg).toLocaleString()} kg volume
                                        </div>
                                    </div>
                                    <Button size="icon" variant="ghost" aria-label={`Delete ${s.name}`} onClick={() => deleteSession(s.id)}>
                                        <Trash2 className="h-4 w-4 text-gray-400" />
                                    </Button>
                                </div>
                                <ul className="mt-2 space-y-1 text-xs text-gray-300">
                                    {s.exercises.map((e) => (
                                        <li key={e.log_id}><span className="text-gray-400">{e.name}:</span> {formatSets(e.sets)}</li>
                                    ))}
                                </ul>
                            </div>
                        ))}
                    </CardContent>
                </Card>
            </div>
        </div>
    )
}
