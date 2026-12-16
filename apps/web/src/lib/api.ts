"use client"

import { useCallback } from "react"
import { signOut, useSession } from "next-auth/react"

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001"

export class ApiError extends Error {
    status: number
    constructor(status: number, message: string) {
        super(message)
        this.status = status
    }
}

async function errorMessage(res: Response): Promise<string> {
    try {
        const body = await res.json()
        if (typeof body.detail === "string") return body.detail
        if (Array.isArray(body.detail) && body.detail[0]?.msg) return body.detail[0].msg
    } catch { }
    return `Request failed (${res.status})`
}

/**
 * Authenticated JSON calls to the FastAPI backend.
 * `ready` is false until the session (and its API token) has loaded.
 * A 401 means the API token expired, so the user is signed out and sent to log in again.
 */
export function useApi() {
    const { data: session, status } = useSession()
    const token = (session as { accessToken?: string } | null)?.accessToken

    const request = useCallback(async <T = unknown>(path: string, init: RequestInit = {}): Promise<T> => {
        const headers = new Headers(init.headers)
        if (token) headers.set("Authorization", `Bearer ${token}`)
        if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
            headers.set("Content-Type", "application/json")
        }
        const res = await fetch(`${API_URL}${path.startsWith("/") ? "" : "/"}${path}`, { ...init, headers })
        if (res.status === 401) {
            await signOut({ redirectTo: "/login" })
            throw new ApiError(401, "Your session expired. Please log in again.")
        }
        if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
        if (res.status === 204) return undefined as T
        return res.json() as Promise<T>
    }, [token])

    return { request, ready: status === "authenticated" && !!token }
}

export { API_URL }
