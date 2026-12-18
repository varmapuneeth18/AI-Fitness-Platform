"use client"

import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Target, User as UserIcon } from "lucide-react"
import { useApi } from "@/lib/api"
import {
    ACTIVITY_LABELS, ActivityLevel, GOAL_LABELS, Goal, Profile, Sex, TargetInfo, Targets, localToday,
} from "@/lib/types"

type Form = {
    full_name: string
    age: string
    sex: Sex | ""
    height_cm: string
    weight_kg: string
    activity_level: ActivityLevel
    goal: Goal
}

const selectClass =
    "w-full h-10 rounded-md bg-white/5 border border-white/10 px-3 text-sm text-white focus:outline-none focus:ring-2 focus:ring-blue-500"

function toForm(p: Profile): Form {
    return {
        full_name: p.full_name ?? "",
        age: p.age?.toString() ?? "",
        sex: p.sex ?? "",
        height_cm: p.height_cm?.toString() ?? "",
        weight_kg: p.weight_kg?.toString() ?? "",
        activity_level: p.activity_level ?? "moderately_active",
        goal: p.goal ?? "general_health",
    }
}

const num = (v: string) => (v.trim() === "" ? null : Number(v))

export default function ProfilePage() {
    const { request, ready } = useApi()
    const [profile, setProfile] = useState<Profile | null>(null)
    const [form, setForm] = useState<Form | null>(null)
    const [targets, setTargets] = useState<TargetInfo | null>(null)
    const [custom, setCustom] = useState<Record<keyof Targets, string>>({ calories: "", protein_g: "", carbs_g: "", fat_g: "", fiber_g: "" })
    const [saving, setSaving] = useState(false)
    const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null)

    const load = async () => {
        const [p, t] = await Promise.all([request<Profile>("/profile"), request<TargetInfo>("/profile/targets")])
        setProfile(p)
        setForm(toForm(p))
        setTargets(t)
        const c = p.custom_targets ?? {}
        setCustom({
            calories: c.calories?.toString() ?? "",
            protein_g: c.protein_g?.toString() ?? "",
            carbs_g: c.carbs_g?.toString() ?? "",
            fat_g: c.fat_g?.toString() ?? "",
            fiber_g: c.fiber_g?.toString() ?? "",
        })
    }

    useEffect(() => {
        if (ready) load().catch((e) => setMessage({ kind: "error", text: e.message }))
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [ready])

    const save = async (e: React.FormEvent) => {
        e.preventDefault()
        if (!form) return
        setSaving(true)
        setMessage(null)
        try {
            const customTargets = Object.fromEntries(
                Object.entries(custom).filter(([, v]) => v.trim() !== "").map(([k, v]) => [k, Number(v)])
            )
            await request<Profile>("/profile", {
                method: "PATCH",
                body: JSON.stringify({
                    full_name: form.full_name.trim() || null,
                    age: num(form.age),
                    sex: form.sex || null,
                    height_cm: num(form.height_cm),
                    weight_kg: num(form.weight_kg),
                    activity_level: form.activity_level,
                    goal: form.goal,
                    custom_targets: Object.keys(customTargets).length ? customTargets : null,
                    today: localToday(),
                }),
            })
            await load()
            setMessage({ kind: "ok", text: "Saved. Your daily targets are updated." })
        } catch (err) {
            setMessage({ kind: "error", text: (err as Error).message })
        } finally {
            setSaving(false)
        }
    }

    if (!form || !profile) {
        return (
            <div className="p-8 text-gray-400">
                {message?.kind === "error" ? message.text : "Loading profile..."}
            </div>
        )
    }

    const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm({ ...form, [key]: value })
    const t = targets?.targets ?? {}

    return (
        <div className="p-4 md:p-8 space-y-8 bg-[#0a0a0a] min-h-screen text-white">
            <div className="flex flex-col gap-2">
                <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight flex items-center gap-3">
                    <UserIcon className="h-8 w-8 text-blue-500" /> Profile
                </h1>
                <p className="text-gray-400">Your details set your daily calorie and macro targets.</p>
            </div>

            {!profile.onboarding_complete && (
                <div className="rounded-xl border border-blue-500/30 bg-blue-500/10 p-4 text-sm text-blue-100">
                    Add your age, sex, height and weight so we can work out targets that fit you.
                </div>
            )}

            <form onSubmit={save} className="grid gap-8 lg:grid-cols-3">
                <Card className="lg:col-span-2 bg-white/5 border-white/10">
                    <CardHeader>
                        <CardTitle className="text-white">About you</CardTitle>
                        <CardDescription>{profile.email}</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-6">
                        <div className="space-y-2">
                            <Label htmlFor="full_name">Name</Label>
                            <Input id="full_name" value={form.full_name} onChange={(e) => set("full_name", e.target.value)}
                                placeholder="Your name" className="bg-white/5 border-white/10" />
                        </div>

                        <div className="grid gap-6 sm:grid-cols-2">
                            <div className="space-y-2">
                                <Label htmlFor="age">Age</Label>
                                <Input id="age" type="number" inputMode="numeric" min={13} max={110} value={form.age}
                                    onChange={(e) => set("age", e.target.value)} className="bg-white/5 border-white/10" />
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="sex">Sex (used for the energy estimate)</Label>
                                <select id="sex" value={form.sex} onChange={(e) => set("sex", e.target.value as Sex | "")} className={selectClass}>
                                    <option value="">Select</option>
                                    <option value="female">Female</option>
                                    <option value="male">Male</option>
                                    <option value="other">Prefer not to say</option>
                                </select>
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="height">Height (cm)</Label>
                                <Input id="height" type="number" inputMode="decimal" min={90} max={260} step="0.1" value={form.height_cm}
                                    onChange={(e) => set("height_cm", e.target.value)} className="bg-white/5 border-white/10" />
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="weight">Current weight (kg)</Label>
                                <Input id="weight" type="number" inputMode="decimal" min={25} max={400} step="0.1" value={form.weight_kg}
                                    onChange={(e) => set("weight_kg", e.target.value)} className="bg-white/5 border-white/10" />
                            </div>
                        </div>

                        <div className="grid gap-6 sm:grid-cols-2">
                            <div className="space-y-2">
                                <Label htmlFor="goal">Goal</Label>
                                <select id="goal" value={form.goal} onChange={(e) => set("goal", e.target.value as Goal)} className={selectClass}>
                                    {(Object.keys(GOAL_LABELS) as Goal[]).map((g) => <option key={g} value={g}>{GOAL_LABELS[g]}</option>)}
                                </select>
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="activity">Activity level</Label>
                                <select id="activity" value={form.activity_level}
                                    onChange={(e) => set("activity_level", e.target.value as ActivityLevel)} className={selectClass}>
                                    {(Object.keys(ACTIVITY_LABELS) as ActivityLevel[]).map((a) => <option key={a} value={a}>{ACTIVITY_LABELS[a]}</option>)}
                                </select>
                            </div>
                        </div>
                    </CardContent>
                </Card>

                <div className="space-y-6">
                    <Card className="bg-white/5 border-white/10">
                        <CardHeader>
                            <CardTitle className="text-white flex items-center gap-2"><Target className="h-5 w-5 text-emerald-400" /> Daily targets</CardTitle>
                            <CardDescription>
                                {targets?.complete
                                    ? `Estimated burn ${targets.tdee} kcal/day. Leave a box empty to use the estimate.`
                                    : "Fill in your details to get an estimate, or set your own numbers."}
                            </CardDescription>
                        </CardHeader>
                        <CardContent className="space-y-3">
                            {([
                                ["calories", "Calories", "kcal"],
                                ["protein_g", "Protein", "g"],
                                ["carbs_g", "Carbs", "g"],
                                ["fat_g", "Fat", "g"],
                                ["fiber_g", "Fiber", "g"],
                            ] as [keyof Targets, string, string][]).map(([key, label, unit]) => (
                                <div key={key} className="flex items-center gap-3">
                                    <Label htmlFor={`t-${key}`} className="w-20 shrink-0">{label}</Label>
                                    <Input id={`t-${key}`} type="number" inputMode="decimal" min={0}
                                        placeholder={t[key] !== undefined && !targets?.custom_keys.includes(key) ? String(t[key]) : ""}
                                        value={custom[key]} onChange={(e) => setCustom({ ...custom, [key]: e.target.value })}
                                        className="bg-white/5 border-white/10" />
                                    <span className="w-8 text-xs text-gray-500">{unit}</span>
                                </div>
                            ))}
                        </CardContent>
                    </Card>

                    <Button type="submit" disabled={saving} className="w-full bg-blue-600 hover:bg-blue-500 font-bold py-6">
                        {saving ? "Saving..." : "Save"}
                    </Button>
                    {message && (
                        <p role="status" className={message.kind === "ok" ? "text-sm text-emerald-400" : "text-sm text-red-400"}>
                            {message.text}
                        </p>
                    )}
                </div>
            </form>
        </div>
    )
}
