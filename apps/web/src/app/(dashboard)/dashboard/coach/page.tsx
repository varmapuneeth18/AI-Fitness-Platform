"use client"

import { Fragment, ReactNode, useEffect, useRef, useState } from "react"
import { Bot, Brain, Camera, Dumbbell, Plus, Scale, Send, Trash2, User, Utensils, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useApi } from "@/lib/api"
import { CoachAction, CoachMemory, CoachMessage, localToday } from "@/lib/types"
import { cn } from "@/lib/utils"

const SUGGESTIONS = [
    "I had 2 eggs and toast for breakfast",
    "What should I eat for dinner to hit my protein?",
    "Log today: bench 3x8 at 60kg, rows 3x10 at 50kg",
    "How did my training go this week?",
]

const ACTION_ICON: Record<CoachAction["type"], typeof Utensils> = {
    food: Utensils,
    workout: Dumbbell,
    weight: Scale,
    profile: User,
    memory: Brain,
}

/** Shrink a photo before upload: phone photos are several MB, the coach needs far less. */
async function resizeImage(file: File, maxSide = 1280): Promise<{ data: string; preview: string }> {
    const bitmap = await createImageBitmap(file)
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement("canvas")
    canvas.width = Math.round(bitmap.width * scale)
    canvas.height = Math.round(bitmap.height * scale)
    canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    const preview = canvas.toDataURL("image/jpeg", 0.85)
    return { data: preview.split(",")[1], preview }
}

/** Minimal formatting for replies: paragraphs, "- " lists and **bold**. No HTML is injected. */
function inline(text: string): ReactNode[] {
    return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
        part.startsWith("**") && part.endsWith("**") && part.length > 4
            ? <strong key={i} className="text-white font-semibold">{part.slice(2, -2)}</strong>
            : <Fragment key={i}>{part}</Fragment>
    )
}

function Formatted({ text }: { text: string }) {
    const blocks: ReactNode[] = []
    let list: string[] = []
    const flush = () => {
        if (list.length) {
            blocks.push(
                <ul key={blocks.length} className="list-disc pl-5 space-y-1">
                    {list.map((item, i) => <li key={i}>{inline(item)}</li>)}
                </ul>
            )
            list = []
        }
    }
    for (const line of text.split("\n")) {
        const item = line.match(/^\s*(?:[-*•]|\d+\.)\s+(.*)$/)
        if (item) {
            list.push(item[1])
        } else {
            flush()
            if (line.trim()) blocks.push(<p key={blocks.length}>{inline(line.replace(/^#+\s*/, ""))}</p>)
        }
    }
    flush()
    return <div className="space-y-2">{blocks}</div>
}

export default function CoachPage() {
    const { request, ready } = useApi()
    const [messages, setMessages] = useState<CoachMessage[]>([])
    const [memories, setMemories] = useState<CoachMemory[]>([])
    const [showMemories, setShowMemories] = useState(false)
    const [input, setInput] = useState("")
    const [photo, setPhoto] = useState<{ data: string; preview: string } | null>(null)
    const [loading, setLoading] = useState(false)
    const [loaded, setLoaded] = useState(false)
    const [error, setError] = useState<string | null>(null)
    const endRef = useRef<HTMLDivElement>(null)
    const fileRef = useRef<HTMLInputElement>(null)

    useEffect(() => {
        if (!ready) return
        Promise.all([
            request<{ messages: CoachMessage[] }>("/coach/conversation"),
            request<CoachMemory[]>("/coach/memories"),
        ])
            .then(([convo, mems]) => {
                setMessages(convo.messages)
                setMemories(mems)
            })
            .catch((e: Error) => setError(e.message))
            .finally(() => setLoaded(true))
    }, [ready, request])

    useEffect(() => {
        endRef.current?.scrollIntoView({ behavior: "smooth" })
    }, [messages, loading])

    const send = async (text: string) => {
        const message = text.trim()
        if ((!message && !photo) || loading) return
        const sentPhoto = photo
        setMessages(prev => [...prev, {
            id: `local-${Date.now()}`, role: "user", text: message, actions: [],
            has_image: !!sentPhoto, preview: sentPhoto?.preview,
        }])
        setInput("")
        setPhoto(null)
        setError(null)
        setLoading(true)
        try {
            const res = await request<{ reply: string; actions: CoachAction[] }>("/coach/chat", {
                method: "POST",
                body: JSON.stringify({
                    message,
                    today: localToday(),
                    image: sentPhoto ? { media_type: "image/jpeg", data: sentPhoto.data } : undefined,
                }),
            })
            setMessages(prev => [...prev, {
                id: `local-${Date.now()}-r`, role: "assistant", text: res.reply, actions: res.actions, has_image: false,
            }])
            if (res.actions.some(a => a.type === "memory")) {
                request<CoachMemory[]>("/coach/memories").then(setMemories).catch(() => { })
            }
        } catch (e) {
            setError((e as Error).message)
        } finally {
            setLoading(false)
        }
    }

    const onPhoto = async (file: File | undefined) => {
        if (!file) return
        try {
            setPhoto(await resizeImage(file))
        } catch {
            setError("That photo couldn't be read. Try a JPEG or PNG.")
        }
        if (fileRef.current) fileRef.current.value = ""
    }

    const newChat = async () => {
        await request("/coach/conversation/new", { method: "POST" })
        setMessages([])
        setError(null)
    }

    const forget = async (id: number) => {
        await request(`/coach/memories/${id}`, { method: "DELETE" })
        setMemories(prev => prev.filter(m => m.id !== id))
    }

    return (
        <div className="p-4 md:p-8 h-[calc(100dvh-5rem)] md:h-screen flex flex-col bg-[#0a0a0a] text-white">
            <div className="flex items-start justify-between gap-3 mb-4">
                <div>
                    <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight flex items-center gap-3">
                        <Bot className="h-8 w-8 text-blue-500" /> Coach
                    </h1>
                    <p className="text-gray-500 text-sm">
                        Tell it what you ate or lifted and it logs it. Ask anything about your training and food.
                    </p>
                </div>
                <div className="flex gap-2 shrink-0">
                    <Button variant="outline" size="sm" onClick={() => setShowMemories(s => !s)}
                        className="border-white/10 bg-white/5 text-gray-300 hover:bg-white/10">
                        <Brain className="h-4 w-4 mr-1" /> {memories.length}
                    </Button>
                    <Button variant="outline" size="sm" onClick={newChat} disabled={loading || messages.length === 0}
                        className="border-white/10 bg-white/5 text-gray-300 hover:bg-white/10">
                        <Plus className="h-4 w-4 mr-1" /> New chat
                    </Button>
                </div>
            </div>

            {showMemories && (
                <div className="mb-4 rounded-2xl border border-white/10 bg-white/[0.03] p-4 text-sm">
                    <p className="font-semibold mb-2">What your coach remembers about you</p>
                    {memories.length === 0 ? (
                        <p className="text-gray-500">Nothing yet. Tell it about injuries, food preferences, your schedule or equipment.</p>
                    ) : (
                        <ul className="space-y-2">
                            {memories.map(m => (
                                <li key={m.id} className="flex items-start justify-between gap-3">
                                    <span className="text-gray-300">{m.note}</span>
                                    <button onClick={() => forget(m.id)} aria-label="Forget this"
                                        className="text-gray-500 hover:text-red-400 shrink-0">
                                        <Trash2 className="h-4 w-4" />
                                    </button>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            )}

            <div className="flex-1 min-h-0 overflow-y-auto rounded-3xl border border-white/5 bg-white/[0.03] p-4 md:p-6 space-y-5">
                {loaded && messages.length === 0 && (
                    <div className="h-full flex flex-col items-center justify-center text-center gap-4 py-8">
                        <Bot className="h-10 w-10 text-blue-500" />
                        <p className="text-gray-400 max-w-sm text-sm">
                            Your coach knows your profile, targets, diary and workouts. Try:
                        </p>
                        <div className="flex flex-wrap justify-center gap-2 max-w-xl">
                            {SUGGESTIONS.map(s => (
                                <button key={s} onClick={() => send(s)}
                                    className="rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs text-gray-300 hover:bg-white/10">
                                    {s}
                                </button>
                            ))}
                        </div>
                        <p className="text-gray-600 text-xs">Or send a photo of your meal.</p>
                    </div>
                )}

                {messages.map(m => (
                    <div key={m.id} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
                        <div className={cn("flex items-end gap-2 max-w-[92%] md:max-w-[75%]", m.role === "user" && "flex-row-reverse")}>
                            <div className={cn("p-2 rounded-xl shrink-0", m.role === "user" ? "bg-blue-600" : "bg-white/10")}>
                                {m.role === "user" ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4 text-blue-400" />}
                            </div>
                            <div className="space-y-2">
                                <div className={cn(
                                    "p-3.5 rounded-2xl text-sm leading-relaxed",
                                    m.role === "user"
                                        ? "bg-blue-600 text-white rounded-br-none"
                                        : "bg-white/[0.07] border border-white/10 text-gray-200 rounded-bl-none"
                                )}>
                                    {m.preview && (
                                        // eslint-disable-next-line @next/next/no-img-element
                                        <img src={m.preview} alt="Photo you sent" className="mb-2 max-h-48 rounded-lg" />
                                    )}
                                    {m.has_image && !m.preview && <p className="text-xs opacity-75 mb-1">📷 Photo</p>}
                                    {m.role === "assistant" ? <Formatted text={m.text} /> : m.text}
                                </div>
                                {m.actions.length > 0 && (
                                    <div className="flex flex-col gap-1">
                                        {m.actions.map((a, i) => {
                                            const Icon = ACTION_ICON[a.type] ?? Utensils
                                            return (
                                                <div key={i} className="flex items-center gap-2 text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/20 rounded-lg px-2.5 py-1.5">
                                                    <Icon className="h-3.5 w-3.5 shrink-0" /> {a.summary}
                                                </div>
                                            )
                                        })}
                                    </div>
                                )}
                            </div>
                        </div>
                    </div>
                ))}

                {loading && (
                    <div className="flex items-center gap-2 text-xs text-gray-500">
                        <span className="flex gap-1">
                            <span className="h-1.5 w-1.5 bg-blue-500 rounded-full animate-bounce [animation-delay:-0.3s]" />
                            <span className="h-1.5 w-1.5 bg-blue-500 rounded-full animate-bounce [animation-delay:-0.15s]" />
                            <span className="h-1.5 w-1.5 bg-blue-500 rounded-full animate-bounce" />
                        </span>
                        Coach is thinking…
                    </div>
                )}
                {error && <p className="text-sm text-red-400">{error}</p>}
                <div ref={endRef} />
            </div>

            <form className="mt-3" onSubmit={e => { e.preventDefault(); send(input) }}>
                {photo && (
                    <div className="mb-2 inline-flex items-start gap-1">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img src={photo.preview} alt="Photo to send" className="h-16 rounded-lg" />
                        <button type="button" onClick={() => setPhoto(null)} aria-label="Remove photo" className="text-gray-400 hover:text-white">
                            <X className="h-4 w-4" />
                        </button>
                    </div>
                )}
                <div className="flex gap-2 items-end">
                    <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden"
                        onChange={e => onPhoto(e.target.files?.[0])} />
                    <Button type="button" variant="outline" onClick={() => fileRef.current?.click()} disabled={loading}
                        aria-label="Add a photo" className="h-12 w-12 p-0 border-white/10 bg-white/5 hover:bg-white/10 rounded-2xl shrink-0">
                        <Camera className="h-5 w-5" />
                    </Button>
                    <textarea
                        value={input}
                        onChange={e => setInput(e.target.value)}
                        onKeyDown={e => {
                            if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input) }
                        }}
                        rows={1}
                        placeholder={photo ? "Add a note (optional)…" : "What did you eat or train? Ask anything…"}
                        className="flex-1 resize-none max-h-32 rounded-2xl bg-white/5 border border-white/10 px-4 py-3 text-sm text-white placeholder:text-gray-600 focus:outline-none focus:ring-2 focus:ring-blue-500"
                    />
                    <Button type="submit" disabled={loading || (!input.trim() && !photo)}
                        aria-label="Send" className="h-12 w-12 p-0 bg-blue-600 hover:bg-blue-500 rounded-2xl shrink-0">
                        <Send className="h-4 w-4" />
                    </Button>
                </div>
            </form>
        </div>
    )
}
