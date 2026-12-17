"use client"

import { useCallback, useEffect, useState } from "react"
import Link from "next/link"
import { Bot, ChevronLeft, ChevronRight, Copy, Pencil, Plus, Search, Trash2, Utensils, X, Zap } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { useApi } from "@/lib/api"
import { FoodDay, FoodItem, FoodLog, MEALS, Meal, localToday } from "@/lib/types"

const selectClass =
    "h-10 rounded-md bg-white/5 border border-white/10 px-3 text-sm text-white focus:outline-none focus:ring-2 focus:ring-blue-500"

function shiftDate(iso: string, days: number): string {
    const [y, m, d] = iso.split("-").map(Number)
    const next = new Date(y, m - 1, d + days)
    return `${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, "0")}-${String(next.getDate()).padStart(2, "0")}`
}

function dayLabel(iso: string): string {
    const today = localToday()
    if (iso === today) return "Today"
    if (iso === shiftDate(today, -1)) return "Yesterday"
    return new Date(iso + "T12:00:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })
}

/** Meal that fits the current time of day, as the default for new entries. */
function mealForNow(): Meal {
    const h = new Date().getHours()
    if (h < 11) return "Breakfast"
    if (h < 16) return "Lunch"
    if (h < 21) return "Dinner"
    return "Snack"
}

function MacroBar({ label, value, target, unit, color }: { label: string; value: number; target?: number; unit: string; color: string }) {
    const pct = target ? Math.min(100, (value / target) * 100) : 0
    const over = target !== undefined && value > target
    return (
        <div className="space-y-1">
            <div className="flex justify-between text-xs">
                <span className="text-gray-400">{label}</span>
                <span className={over ? "text-amber-400" : "text-gray-300"}>
                    {Math.round(value)}{target !== undefined ? ` / ${target}` : ""} {unit}
                </span>
            </div>
            <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                <div className={`h-full rounded-full ${over ? "bg-amber-400" : color}`} style={{ width: `${pct}%` }} />
            </div>
        </div>
    )
}

/** A real serving (e.g. "1 egg = 50 g"), not a placeholder like "1 g-serving = 100 g". */
function hasServing(f: FoodItem): boolean {
    const unit = (f.serving_unit ?? "").trim().toLowerCase()
    return !!f.serving_size_g && !["g", "gram", "grams", "100g", "100 g"].includes(unit)
}

type Pending = { food: FoodItem; amount: string; unit: "g" | "serving"; meal: Meal }

/** Quick-add estimates are stored as a notional 100 g "portion"; show them as portions, not weights. */
function amountLabel(log: FoodLog): string {
    const f = log.food_item
    if (f.serving_unit === "portion" && f.serving_size_g) {
        const n = Math.round((log.quantity_g / f.serving_size_g) * 100) / 100
        return `${n} portion${n === 1 ? "" : "s"}`
    }
    return `${Math.round(log.quantity_g)} g`
}

export default function NutritionPage() {
    const { request, ready } = useApi()
    const [date, setDate] = useState(localToday())
    const [day, setDay] = useState<FoodDay | null>(null)
    const [query, setQuery] = useState("")
    const [results, setResults] = useState<FoodItem[]>([])
    const [recent, setRecent] = useState<FoodItem[]>([])
    const [pending, setPending] = useState<Pending | null>(null)
    const [editing, setEditing] = useState<{ id: number; grams: string; meal: Meal } | null>(null)
    const [showCustom, setShowCustom] = useState(false)
    const [showQuick, setShowQuick] = useState(false)
    const [error, setError] = useState<string | null>(null)

    const loadDay = useCallback(async () => {
        setDay(await request<FoodDay>(`/nutrition/day?date=${date}`))
    }, [request, date])

    useEffect(() => {
        if (!ready) return
        request<FoodDay>(`/nutrition/day?date=${date}`).then(setDay).catch((e) => setError(e.message))
        request<FoodItem[]>("/nutrition/recent").then(setRecent).catch(() => { })
    }, [ready, date, request])

    // Debounced search. Short queries show nothing (see `shown` below) rather than clearing state here.
    useEffect(() => {
        if (!ready || query.trim().length < 2) return
        const handle = setTimeout(() => {
            request<FoodItem[]>(`/nutrition/search?q=${encodeURIComponent(query.trim())}`)
                .then(setResults)
                .catch((e) => setError(e.message))
        }, 250)
        return () => clearTimeout(handle)
    }, [query, ready, request])

    const choose = (food: FoodItem) => {
        setPending({
            food,
            unit: hasServing(food) ? "serving" : "g",
            amount: hasServing(food) ? "1" : "100",
            meal: mealForNow(),
        })
        setQuery("")
        setResults([])
    }

    const pendingGrams = (p: Pending) => {
        const n = Number(p.amount) || 0
        return p.unit === "serving" ? n * (p.food.serving_size_g ?? 0) : n
    }

    const addPending = async () => {
        if (!pending) return
        const grams = pendingGrams(pending)
        if (grams <= 0) return setError("Enter an amount greater than zero.")
        setError(null)
        try {
            await request<FoodLog>("/nutrition/log", {
                method: "POST",
                body: JSON.stringify({ food_item_id: pending.food.id, quantity_g: grams, meal_type: pending.meal, date }),
            })
            setPending(null)
            await loadDay()
            request<FoodItem[]>("/nutrition/recent").then(setRecent).catch(() => { })
        } catch (e) {
            setError((e as Error).message)
        }
    }

    const saveEdit = async () => {
        if (!editing) return
        const grams = Number(editing.grams)
        if (!grams || grams <= 0) return setError("Enter an amount greater than zero.")
        try {
            await request(`/nutrition/log/${editing.id}`, {
                method: "PATCH",
                body: JSON.stringify({ quantity_g: grams, meal_type: editing.meal }),
            })
            setEditing(null)
            await loadDay()
        } catch (e) {
            setError((e as Error).message)
        }
    }

    const remove = async (id: number) => {
        try {
            await request(`/nutrition/log/${id}`, { method: "DELETE" })
            await loadDay()
        } catch (e) {
            setError((e as Error).message)
        }
    }

    const copyFromYesterday = async (meal: Meal) => {
        setError(null)
        try {
            await request("/nutrition/copy", {
                method: "POST",
                body: JSON.stringify({ from_date: shiftDate(date, -1), to_date: date, meal_type: meal }),
            })
            await loadDay()
        } catch (e) {
            setError((e as Error).message)
        }
    }

    const shown = query.trim().length >= 2 ? results : []
    const t = day?.targets ?? {}
    const totals = day?.totals
    const remaining = day?.remaining.calories

    return (
        <div className="p-4 md:p-8 space-y-6 bg-[#0a0a0a] min-h-screen text-white">
            <div className="flex flex-wrap items-center justify-between gap-4">
                <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight">Food diary</h1>
                <div className="flex items-center gap-2">
                    <Button variant="ghost" size="icon" aria-label="Previous day" onClick={() => setDate(shiftDate(date, -1))}>
                        <ChevronLeft className="h-5 w-5" />
                    </Button>
                    <span className="min-w-28 text-center font-semibold">{dayLabel(date)}</span>
                    <Button variant="ghost" size="icon" aria-label="Next day" disabled={date >= localToday()}
                        onClick={() => setDate(shiftDate(date, 1))}>
                        <ChevronRight className="h-5 w-5" />
                    </Button>
                </div>
            </div>

            {error && (
                <div role="alert" className="flex items-start justify-between gap-4 rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-200">
                    {error}
                    <button aria-label="Dismiss" onClick={() => setError(null)}><X className="h-4 w-4" /></button>
                </div>
            )}

            {/* Summary */}
            <Card className="bg-white/5 border-white/10">
                <CardContent className="pt-6 grid gap-6 md:grid-cols-[auto_1fr] md:items-center">
                    <div className="text-center md:text-left md:pr-8 md:border-r md:border-white/10">
                        <div className="text-xs uppercase tracking-wider text-gray-400">Calories left</div>
                        <div className={`text-5xl font-black ${remaining !== undefined && remaining < 0 ? "text-amber-400" : "text-white"}`}>
                            {remaining !== undefined ? Math.round(remaining) : "—"}
                        </div>
                        <div className="text-xs text-gray-500">
                            {t.calories !== undefined ? `${t.calories} goal − ${Math.round(totals?.calories ?? 0)} eaten` : `${Math.round(totals?.calories ?? 0)} kcal eaten`}
                        </div>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                        <MacroBar label="Protein" value={totals?.protein ?? 0} target={t.protein_g} unit="g" color="bg-blue-500" />
                        <MacroBar label="Carbs" value={totals?.carbs ?? 0} target={t.carbs_g} unit="g" color="bg-emerald-500" />
                        <MacroBar label="Fat" value={totals?.fat ?? 0} target={t.fat_g} unit="g" color="bg-orange-500" />
                        <MacroBar label="Fiber" value={totals?.fiber ?? 0} target={t.fiber_g} unit="g" color="bg-violet-500" />
                    </div>
                </CardContent>
                {day && !day.targets_complete && (
                    <p className="px-6 pb-4 text-xs text-gray-400">
                        <Link href="/dashboard/profile" className="text-blue-400 underline">Complete your profile</Link> to get calorie and macro targets.
                    </p>
                )}
            </Card>

            <div className="grid gap-6 lg:grid-cols-[2fr_3fr]">
                {/* Add food */}
                <Card className="bg-white/5 border-white/10 h-fit">
                    <CardHeader>
                        <CardTitle className="text-white text-lg">Add food</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-4">
                        <div className="relative">
                            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-500" />
                            <Input placeholder="Search foods (e.g. chicken, oats)" value={query} aria-label="Search foods"
                                onChange={(e) => setQuery(e.target.value)} className="pl-10 bg-black/40 border-white/10" />
                        </div>

                        {shown.length > 0 && (
                            <ul className="max-h-72 overflow-y-auto rounded-xl border border-white/10 divide-y divide-white/5">
                                {shown.map((f) => (
                                    <li key={f.id}>
                                        <button onClick={() => choose(f)} className="w-full text-left p-3 hover:bg-white/5">
                                            <div className="font-medium">{f.name}{f.brand ? <span className="text-gray-500"> · {f.brand}</span> : null}</div>
                                            <div className="text-xs text-gray-500">
                                                {Math.round(f.calories_per_100g)} kcal · P {f.protein_per_100g}g · C {f.carbs_per_100g}g · F {f.fat_per_100g}g per 100 g
                                                {f.is_custom ? " · your food" : ""}
                                            </div>
                                        </button>
                                    </li>
                                ))}
                            </ul>
                        )}
                        {query.trim().length >= 2 && shown.length === 0 && (
                            <p className="text-sm text-gray-500">
                                No matches. <button className="text-blue-400 underline" onClick={() => setShowCustom(true)}>Create your own food</button>
                            </p>
                        )}

                        {pending && (
                            <div className="rounded-xl border border-blue-500/30 bg-blue-500/5 p-4 space-y-3">
                                <div className="flex justify-between gap-2">
                                    <div className="font-semibold">{pending.food.name}</div>
                                    <button aria-label="Cancel" onClick={() => setPending(null)}><X className="h-4 w-4 text-gray-400" /></button>
                                </div>
                                <div className="flex gap-2">
                                    <Input type="number" inputMode="decimal" min={0} step="any" aria-label="Amount" value={pending.amount}
                                        onChange={(e) => setPending({ ...pending, amount: e.target.value })} className="w-24 bg-black/40 border-white/10" />
                                    <select aria-label="Unit" value={pending.unit} className={selectClass}
                                        onChange={(e) => setPending({ ...pending, unit: e.target.value as "g" | "serving" })}>
                                        <option value="g">grams</option>
                                        {hasServing(pending.food) && (
                                            <option value="serving">
                                                {pending.food.serving_unit ?? "serving"} ({pending.food.serving_size_g} g)
                                            </option>
                                        )}
                                    </select>
                                    <select aria-label="Meal" value={pending.meal} className={selectClass}
                                        onChange={(e) => setPending({ ...pending, meal: e.target.value as Meal })}>
                                        {MEALS.map((m) => <option key={m}>{m}</option>)}
                                    </select>
                                </div>
                                <div className="text-sm text-gray-300">
                                    {Math.round(pending.food.calories_per_100g * pendingGrams(pending) / 100)} kcal ·
                                    P {Math.round(pending.food.protein_per_100g * pendingGrams(pending) / 100)}g
                                </div>
                                <Button onClick={addPending} className="w-full bg-blue-600 hover:bg-blue-500">
                                    <Plus className="mr-2 h-4 w-4" /> Add to {pending.meal}
                                </Button>
                            </div>
                        )}

                        {!pending && recent.length > 0 && query.trim().length < 2 && (
                            <div className="space-y-2">
                                <div className="text-xs uppercase tracking-wider text-gray-500">Recent</div>
                                <div className="flex flex-wrap gap-2">
                                    {recent.map((f) => (
                                        <button key={f.id} onClick={() => choose(f)}
                                            className="rounded-full border border-white/10 px-3 py-1 text-sm hover:bg-white/10">
                                            {f.name}
                                        </button>
                                    ))}
                                </div>
                            </div>
                        )}

                        <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
                            <button className="text-blue-400 underline inline-flex items-center gap-1" onClick={() => { setShowQuick(!showQuick); setShowCustom(false) }}>
                                <Zap className="h-3.5 w-3.5" /> {showQuick ? "Hide quick add" : "Quick add calories"}
                            </button>
                            <button className="text-blue-400 underline" onClick={() => { setShowCustom(!showCustom); setShowQuick(false) }}>
                                {showCustom ? "Hide custom food form" : "Create a custom food"}
                            </button>
                            <Link href="/dashboard/coach" className="text-blue-400 underline inline-flex items-center gap-1">
                                <Bot className="h-3.5 w-3.5" /> Describe it or send a photo to the coach
                            </Link>
                        </div>
                        {showQuick && (
                            <QuickAddForm
                                date={date}
                                onAdded={async () => { setShowQuick(false); await loadDay(); request<FoodItem[]>("/nutrition/recent").then(setRecent).catch(() => { }) }}
                                onError={setError}
                            />
                        )}
                        {showCustom && (
                            <CustomFoodForm
                                onCreated={(f) => { setShowCustom(false); choose(f) }}
                                onError={setError}
                            />
                        )}
                    </CardContent>
                </Card>

                {/* Diary */}
                <div className="space-y-4">
                    {MEALS.map((meal) => {
                        const entries = day?.meals[meal] ?? []
                        return (
                            <Card key={meal} className="bg-white/5 border-white/10">
                                <CardHeader className="flex flex-row items-center justify-between py-4">
                                    <CardTitle className="text-white text-base">{meal}</CardTitle>
                                    <div className="flex items-center gap-3">
                                        {day && entries.length === 0 && (
                                            <button onClick={() => copyFromYesterday(meal)}
                                                className="text-xs text-gray-400 hover:text-white inline-flex items-center gap-1">
                                                <Copy className="h-3.5 w-3.5" /> Same as yesterday
                                            </button>
                                        )}
                                        <span className="text-sm text-gray-400">{Math.round(day?.meal_calories[meal] ?? 0)} kcal</span>
                                    </div>
                                </CardHeader>
                                {entries.length > 0 && (
                                    <CardContent className="pt-0 divide-y divide-white/5">
                                        {entries.map((log) => editing?.id === log.id ? (
                                            <div key={log.id} className="py-3 flex flex-wrap items-center gap-2">
                                                <span className="flex-1 min-w-32 font-medium">{log.food_item.name}</span>
                                                <Input type="number" inputMode="decimal" aria-label="Grams" value={editing.grams}
                                                    onChange={(e) => setEditing({ ...editing, grams: e.target.value })}
                                                    className="w-24 bg-black/40 border-white/10" />
                                                <span className="text-sm text-gray-400">g</span>
                                                <select aria-label="Meal" value={editing.meal} className={selectClass}
                                                    onChange={(e) => setEditing({ ...editing, meal: e.target.value as Meal })}>
                                                    {MEALS.map((m) => <option key={m}>{m}</option>)}
                                                </select>
                                                <Button size="sm" onClick={saveEdit} className="bg-blue-600 hover:bg-blue-500">Save</Button>
                                                <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
                                            </div>
                                        ) : (
                                            <div key={log.id} className="py-3 flex items-center gap-3">
                                                <div className="flex-1 min-w-0">
                                                    <div className="font-medium truncate">{log.food_item.name}</div>
                                                    <div className="text-xs text-gray-500">
                                                        {amountLabel(log)} · P {Math.round(log.protein)}g · C {Math.round(log.carbs)}g · F {Math.round(log.fat)}g
                                                    </div>
                                                </div>
                                                <span className="font-semibold">{Math.round(log.calories)}</span>
                                                <Button size="icon" variant="ghost" aria-label={`Edit ${log.food_item.name}`}
                                                    onClick={() => setEditing({ id: log.id, grams: String(log.quantity_g), meal: log.meal_type })}>
                                                    <Pencil className="h-4 w-4 text-gray-400" />
                                                </Button>
                                                <Button size="icon" variant="ghost" aria-label={`Delete ${log.food_item.name}`} onClick={() => remove(log.id)}>
                                                    <Trash2 className="h-4 w-4 text-gray-400" />
                                                </Button>
                                            </div>
                                        ))}
                                    </CardContent>
                                )}
                            </Card>
                        )
                    })}
                    {day && Object.values(day.meals).every((m) => m.length === 0) && (
                        <div className="text-center py-6 text-gray-500 flex flex-col items-center gap-2">
                            <Utensils className="h-6 w-6" />
                            Nothing logged for {dayLabel(date).toLowerCase()} yet.
                        </div>
                    )}
                </div>
            </div>
        </div>
    )
}

function CustomFoodForm({ onCreated, onError }: { onCreated: (f: FoodItem) => void; onError: (msg: string) => void }) {
    const { request } = useApi()
    const [f, setF] = useState({ name: "", serving_size_g: "", serving_unit: "", calories: "", protein_g: "", carbs_g: "", fat_g: "" })
    const [saving, setSaving] = useState(false)

    const submit = async (e: React.FormEvent) => {
        e.preventDefault()
        setSaving(true)
        try {
            const food = await request<FoodItem>("/nutrition/foods", {
                method: "POST",
                body: JSON.stringify({
                    name: f.name,
                    serving_size_g: Number(f.serving_size_g),
                    serving_unit: f.serving_unit || null,
                    calories: Number(f.calories),
                    protein_g: Number(f.protein_g || 0),
                    carbs_g: Number(f.carbs_g || 0),
                    fat_g: Number(f.fat_g || 0),
                }),
            })
            onCreated(food)
        } catch (err) {
            onError((err as Error).message)
        } finally {
            setSaving(false)
        }
    }

    const field = (key: keyof typeof f, label: string, opts: { required?: boolean; type?: string } = {}) => (
        <div className="space-y-1">
            <Label htmlFor={`cf-${key}`} className="text-xs">{label}</Label>
            <Input id={`cf-${key}`} type={opts.type ?? "number"} inputMode={opts.type ? undefined : "decimal"} step="any" min={0}
                required={opts.required} value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })}
                className="bg-black/40 border-white/10" />
        </div>
    )

    return (
        <form onSubmit={submit} className="rounded-xl border border-white/10 p-4 space-y-3">
            <p className="text-xs text-gray-400">Enter the values for one serving, as printed on the label.</p>
            {field("name", "Name", { required: true, type: "text" })}
            <div className="grid grid-cols-2 gap-3">
                {field("serving_size_g", "Serving size (g)", { required: true })}
                {field("serving_unit", "Serving name (e.g. bar)", { type: "text" })}
                {field("calories", "Calories", { required: true })}
                {field("protein_g", "Protein (g)")}
                {field("carbs_g", "Carbs (g)")}
                {field("fat_g", "Fat (g)")}
            </div>
            <Button type="submit" disabled={saving} className="w-full bg-blue-600 hover:bg-blue-500">
                {saving ? "Saving..." : "Save food"}
            </Button>
        </form>
    )
}

function QuickAddForm({ date, onAdded, onError }: { date: string; onAdded: () => void; onError: (msg: string) => void }) {
    const { request } = useApi()
    const [f, setF] = useState({ name: "", calories: "", protein_g: "", carbs_g: "", fat_g: "" })
    const [meal, setMeal] = useState<Meal>(mealForNow())
    const [saving, setSaving] = useState(false)

    const submit = async (e: React.FormEvent) => {
        e.preventDefault()
        setSaving(true)
        try {
            await request("/nutrition/quick-add", {
                method: "POST",
                body: JSON.stringify({
                    name: f.name.trim() || "Quick add",
                    calories: Number(f.calories),
                    protein_g: Number(f.protein_g || 0),
                    carbs_g: Number(f.carbs_g || 0),
                    fat_g: Number(f.fat_g || 0),
                    meal_type: meal,
                    date,
                }),
            })
            onAdded()
        } catch (err) {
            onError((err as Error).message)
        } finally {
            setSaving(false)
        }
    }

    const num = (key: keyof typeof f, label: string, required = false) => (
        <div className="space-y-1">
            <Label htmlFor={`qa-${key}`} className="text-xs">{label}</Label>
            <Input id={`qa-${key}`} type="number" inputMode="decimal" step="any" min={0} required={required}
                value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })} className="bg-black/40 border-white/10" />
        </div>
    )

    return (
        <form onSubmit={submit} className="rounded-xl border border-white/10 p-4 space-y-3">
            <p className="text-xs text-gray-400">For a meal you know the totals of, like a restaurant dish or a home-cooked plate.</p>
            <div className="space-y-1">
                <Label htmlFor="qa-name" className="text-xs">What was it?</Label>
                <Input id="qa-name" placeholder="e.g. Chipotle bowl" value={f.name}
                    onChange={(e) => setF({ ...f, name: e.target.value })} className="bg-black/40 border-white/10" />
            </div>
            <div className="grid grid-cols-2 gap-3">
                {num("calories", "Calories", true)}
                <div className="space-y-1">
                    <Label htmlFor="qa-meal" className="text-xs">Meal</Label>
                    <select id="qa-meal" value={meal} className={selectClass + " w-full"} onChange={(e) => setMeal(e.target.value as Meal)}>
                        {MEALS.map((m) => <option key={m}>{m}</option>)}
                    </select>
                </div>
                {num("protein_g", "Protein (g)")}
                {num("carbs_g", "Carbs (g)")}
                {num("fat_g", "Fat (g)")}
            </div>
            <Button type="submit" disabled={saving} className="w-full bg-blue-600 hover:bg-blue-500">
                {saving ? "Adding..." : `Add to ${meal}`}
            </Button>
        </form>
    )
}
