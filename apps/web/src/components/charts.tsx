"use client"

// Small SVG charts for the dark app surface. Colors are validated for the dark
// background (blue/orange categorical pair, CVD ΔE 27.5, ≥3:1 contrast).
// Every chart has a hover readout and a table view, so no value is hover-only.

import { ReactNode, useRef, useState } from "react"

export const SERIES_1 = "#338ced" // blue: the measured values
export const SERIES_2 = "#e76624" // orange: the trend / second series
const GRID = "rgba(255,255,255,0.08)"
const AXIS_TEXT = "#9c9c9c"
const REFERENCE = "#9c9c9c"

const W = 640
const PAD = { top: 12, right: 12, bottom: 24, left: 40 }

export function shortDate(iso: string): string {
    return new Date(iso + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" })
}

function niceTicks(min: number, max: number, count = 4): number[] {
    if (min === max) { min -= 1; max += 1 }
    const raw = (max - min) / count
    const mag = Math.pow(10, Math.floor(Math.log10(raw)))
    const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) ?? raw
    const out: number[] = []
    for (let v = Math.floor(min / step) * step; v <= max + step * 0.001; v += step) out.push(Math.round(v * 100) / 100)
    return out
}

function Tooltip({ x, y, children }: { x: number; y: number; children: ReactNode }) {
    // x/y as percentages of the chart box, so it lines up at any width.
    const flip = x > 65
    return (
        <div
            role="status"
            className="pointer-events-none absolute z-10 rounded-lg border border-white/10 bg-[#1f1f1f] px-2.5 py-1.5 text-xs text-gray-200 shadow-lg whitespace-nowrap"
            style={{ left: `${x}%`, top: `${y}%`, transform: `translate(${flip ? "calc(-100% - 10px)" : "10px"}, -50%)` }}
        >
            {children}
        </div>
    )
}

function TableView({ caption, headers, rows }: { caption: string; headers: string[]; rows: (string | number)[][] }) {
    return (
        <details className="mt-2 text-xs text-gray-400">
            <summary className="cursor-pointer select-none hover:text-gray-200">View as table</summary>
            <div className="mt-2 max-h-56 overflow-y-auto">
                <table className="w-full text-left">
                    <caption className="sr-only">{caption}</caption>
                    <thead><tr>{headers.map(h => <th key={h} className="py-1 pr-3 font-medium text-gray-300">{h}</th>)}</tr></thead>
                    <tbody>
                        {rows.map((r, i) => (
                            <tr key={i} className="border-t border-white/5">{r.map((c, j) => <td key={j} className="py-1 pr-3">{c}</td>)}</tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </details>
    )
}

export interface WeightPoint { date: string; weight_kg: number; trend_kg: number }

/** Weigh-ins as dots, the 7-day average as a line. One axis (kg). */
export function WeightChart({ points, start, end, height = 220 }: { points: WeightPoint[]; start: string; end: string; height?: number }) {
    const [hover, setHover] = useState<number | null>(null)
    const svgRef = useRef<SVGSVGElement>(null)
    const t0 = new Date(start + "T12:00:00").getTime()
    const t1 = Math.max(new Date(end + "T12:00:00").getTime(), t0 + 86400000)
    const values = points.flatMap(p => [p.weight_kg, p.trend_kg])
    const ticks = niceTicks(Math.min(...values) - 0.5, Math.max(...values) + 0.5)
    const lo = ticks[0], hi = ticks[ticks.length - 1]
    const x = (iso: string) => PAD.left + ((new Date(iso + "T12:00:00").getTime() - t0) / (t1 - t0)) * (W - PAD.left - PAD.right)
    const y = (v: number) => PAD.top + (1 - (v - lo) / (hi - lo)) * (height - PAD.top - PAD.bottom)
    const trendPath = points.map((p, i) => `${i ? "L" : "M"}${x(p.date).toFixed(1)},${y(p.trend_kg).toFixed(1)}`).join("")

    const onMove = (e: React.PointerEvent) => {
        const rect = svgRef.current!.getBoundingClientRect()
        const px = ((e.clientX - rect.left) / rect.width) * W
        let best = 0
        points.forEach((p, i) => { if (Math.abs(x(p.date) - px) < Math.abs(x(points[best].date) - px)) best = i })
        setHover(best)
    }
    const h = hover !== null ? points[hover] : null

    return (
        <div>
            <div className="flex gap-4 text-xs text-gray-400 mb-1">
                <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: SERIES_1 }} />Weigh-in</span>
                <span className="inline-flex items-center gap-1.5"><span className="h-0.5 w-3 rounded" style={{ background: SERIES_2 }} />7-day average</span>
            </div>
            <div className="relative">
                <svg ref={svgRef} viewBox={`0 0 ${W} ${height}`} className="w-full h-auto touch-none" role="img"
                    aria-label={`Weight from ${shortDate(start)} to ${shortDate(end)}`}
                    onPointerMove={onMove} onPointerLeave={() => setHover(null)}>
                    {ticks.map(t => (
                        <g key={t}>
                            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} stroke={GRID} />
                            <text x={PAD.left - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill={AXIS_TEXT}>{t}</text>
                        </g>
                    ))}
                    <text x={PAD.left} y={height - 6} fontSize="11" fill={AXIS_TEXT}>{shortDate(start)}</text>
                    <text x={W - PAD.right} y={height - 6} fontSize="11" fill={AXIS_TEXT} textAnchor="end">{shortDate(end)}</text>
                    {h && <line x1={x(h.date)} x2={x(h.date)} y1={PAD.top} y2={height - PAD.bottom} stroke="rgba(255,255,255,0.3)" />}
                    {points.length > 1 && <path d={trendPath} fill="none" stroke={SERIES_2} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />}
                    {points.map((p, i) => (
                        <circle key={p.date} cx={x(p.date)} cy={y(p.weight_kg)} r={hover === i ? 5 : 4}
                            fill={SERIES_1} stroke="#141414" strokeWidth={2} />
                    ))}
                </svg>
                {h && (
                    <Tooltip x={(x(h.date) / W) * 100} y={(y(h.weight_kg) / height) * 100}>
                        <div className="text-gray-400">{shortDate(h.date)}</div>
                        <div><strong className="text-white">{h.weight_kg} kg</strong> weigh-in</div>
                        <div><strong className="text-white">{h.trend_kg} kg</strong> 7-day avg</div>
                    </Tooltip>
                )}
            </div>
            <TableView caption="Weigh-ins" headers={["Date", "Weight (kg)", "7-day avg (kg)"]}
                rows={[...points].reverse().map(p => [shortDate(p.date), p.weight_kg, p.trend_kg])} />
        </div>
    )
}

export interface Bar { key: string; label: string; value: number | null }

/** Bars from zero, with an optional dashed target line. Empty (null) days leave a gap. */
export function BarChart({ bars, target, targetLabel, unit, height = 200, format = (v: number) => String(Math.round(v)) }: {
    bars: Bar[]; target?: number; targetLabel?: string; unit: string; height?: number; format?: (v: number) => string
}) {
    const [hover, setHover] = useState<number | null>(null)
    const max = Math.max(1, target ?? 0, ...bars.map(b => b.value ?? 0)) * 1.08
    const ticks = niceTicks(0, max, 4).filter(t => t <= max)
    const top = ticks[ticks.length - 1] > max ? ticks[ticks.length - 1] : max
    const plotW = W - PAD.left - PAD.right
    const slot = plotW / Math.max(bars.length, 1)
    const barW = Math.max(2, Math.min(28, slot - 2)) // ≥2px gap between bars
    const y = (v: number) => PAD.top + (1 - v / top) * (height - PAD.top - PAD.bottom)
    const base = y(0)
    const h = hover !== null ? bars[hover] : null
    const labelEvery = Math.ceil(bars.length / 6)

    return (
        <div>
            <div className="relative">
                <svg viewBox={`0 0 ${W} ${height}`} className="w-full h-auto" role="img" aria-label={`${unit} per period`}
                    onPointerLeave={() => setHover(null)}>
                    {ticks.map(t => (
                        <g key={t}>
                            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} stroke={GRID} />
                            <text x={PAD.left - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill={AXIS_TEXT}>{format(t)}</text>
                        </g>
                    ))}
                    {bars.map((b, i) => {
                        const cx = PAD.left + slot * i + slot / 2
                        const v = b.value ?? 0
                        const top = y(v)
                        const r = Math.min(4, barW / 2, (base - top) / 2)
                        return (
                            <g key={b.key}>
                                {b.value !== null && v > 0 && (
                                    <path
                                        d={`M${cx - barW / 2},${base}V${top + r}Q${cx - barW / 2},${top} ${cx - barW / 2 + r},${top}H${cx + barW / 2 - r}Q${cx + barW / 2},${top} ${cx + barW / 2},${top + r}V${base}Z`}
                                        fill={SERIES_1} opacity={hover === null || hover === i ? 1 : 0.55}
                                    />
                                )}
                                {i % labelEvery === 0 && (
                                    <text x={cx} y={height - 6} textAnchor="middle" fontSize="11" fill={AXIS_TEXT}>{b.label}</text>
                                )}
                                {/* Hit target: the full column, bigger than the bar. */}
                                <rect x={cx - slot / 2} y={PAD.top} width={slot} height={base - PAD.top} fill="transparent"
                                    tabIndex={0} aria-label={`${b.label}: ${b.value === null ? "nothing logged" : `${format(b.value)} ${unit}`}`}
                                    onPointerEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} />
                            </g>
                        )
                    })}
                    {target !== undefined && (
                        <g>
                            <line x1={PAD.left} x2={W - PAD.right} y1={y(target)} y2={y(target)} stroke={REFERENCE} strokeDasharray="4 4" />
                            <text x={W - PAD.right} y={y(target) - 4} textAnchor="end" fontSize="11" fill={AXIS_TEXT}>{targetLabel ?? "Target"}</text>
                        </g>
                    )}
                    <line x1={PAD.left} x2={W - PAD.right} y1={base} y2={base} stroke="rgba(255,255,255,0.2)" />
                </svg>
                {h && hover !== null && (
                    <Tooltip x={((PAD.left + slot * hover + slot / 2) / W) * 100} y={(y((h.value ?? 0)) / height) * 100}>
                        <div className="text-gray-400">{h.label}</div>
                        <div>{h.value === null ? "Nothing logged" : <><strong className="text-white">{format(h.value)}</strong> {unit}</>}</div>
                        {target !== undefined && h.value !== null && (
                            <div className="text-gray-400">{h.value >= target ? "+" : "−"}{format(Math.abs(h.value - target))} vs target</div>
                        )}
                    </Tooltip>
                )}
            </div>
            <TableView caption={unit} headers={["Period", unit]} rows={[...bars].reverse().map(b => [b.label, b.value === null ? "—" : format(b.value)])} />
        </div>
    )
}

/** A tiny trend line for a list row; the numbers beside it carry the values. */
export function Sparkline({ values, width = 96, height = 28 }: { values: number[]; width?: number; height?: number }) {
    if (values.length < 2) return <div style={{ width, height }} />
    const lo = Math.min(...values), hi = Math.max(...values)
    const span = hi - lo || 1
    const pts = values.map((v, i) => `${((i / (values.length - 1)) * (width - 4) + 2).toFixed(1)},${(height - 3 - ((v - lo) / span) * (height - 6)).toFixed(1)}`)
    return (
        <svg width={width} height={height} aria-hidden="true">
            <polyline points={pts.join(" ")} fill="none" stroke={SERIES_1} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        </svg>
    )
}
