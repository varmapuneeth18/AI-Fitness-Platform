// Shapes returned by the FastAPI backend (apps/api).

export type Goal = "fat_loss" | "muscle_gain" | "maintenance" | "strength" | "general_health"
export type ActivityLevel = "sedentary" | "lightly_active" | "moderately_active" | "very_active" | "extra_active"
export type Sex = "male" | "female" | "other"
export type Meal = "Breakfast" | "Lunch" | "Dinner" | "Snack"
export const MEALS: Meal[] = ["Breakfast", "Lunch", "Dinner", "Snack"]

export interface Targets {
    calories?: number
    protein_g?: number
    carbs_g?: number
    fat_g?: number
    fiber_g?: number
}

export interface Profile {
    email: string
    full_name: string | null
    age: number | null
    height_cm: number | null
    weight_kg: number | null
    sex: Sex | null
    activity_level: ActivityLevel | null
    goal: Goal | null
    dietary_restrictions: string[]
    equipment: string[]
    custom_targets: Targets | null
    onboarding_complete: boolean
}

export interface TargetInfo {
    complete: boolean
    missing_fields: string[]
    targets: Targets
    bmr: number | null
    tdee: number | null
    custom_keys: string[]
}

export interface FoodItem {
    id: number
    name: string
    brand: string | null
    calories_per_100g: number
    protein_per_100g: number
    carbs_per_100g: number
    fat_per_100g: number
    fiber_per_100g: number | null
    serving_size_g: number | null
    serving_unit: string | null
    is_custom: boolean
}

export interface FoodLog {
    id: number
    food_item: FoodItem
    quantity_g: number
    calories: number
    protein: number
    carbs: number
    fat: number
    fiber: number | null
    meal_type: Meal
    date: string
}

export interface FoodDay {
    date: string
    meals: Record<Meal, FoodLog[]>
    meal_calories: Record<Meal, number>
    totals: { calories: number; protein: number; carbs: number; fat: number; fiber: number }
    targets: Targets
    targets_complete: boolean
    remaining: { calories?: number; protein?: number; carbs?: number; fat?: number; fiber?: number }
}

export interface SetEntry {
    weight: number
    reps: number
    rpe?: number | null
}

export interface TodayWorkout {
    plan_id: number
    template_session_index: number
    session_name: string
    completed_today: boolean
    completed_session_id: number | null
    exercises: {
        id: number
        name: string
        muscle_group: string | null
        target: string
        last_time: { date: string; sets: SetEntry[] } | null
    }[]
    unresolved_exercises: string[]
}

export interface WorkoutSession {
    id: number
    date: string
    name: string
    plan_id: number | null
    template_session_index: number | null
    completed: boolean
    exercises: { log_id: number; exercise_id: number; name: string | null; sets: SetEntry[]; notes: string | null; volume_kg: number }[]
    total_sets: number
    volume_kg: number
}

export const GOAL_LABELS: Record<Goal, string> = {
    fat_loss: "Lose fat",
    muscle_gain: "Build muscle",
    strength: "Get stronger",
    maintenance: "Maintain weight",
    general_health: "General health",
}

export const ACTIVITY_LABELS: Record<ActivityLevel, string> = {
    sedentary: "Sedentary (desk job, little exercise)",
    lightly_active: "Lightly active (1-3 workouts a week)",
    moderately_active: "Moderately active (3-5 workouts a week)",
    very_active: "Very active (6-7 workouts a week)",
    extra_active: "Extra active (physical job + training)",
}

/** Today's date in the user's own timezone, as YYYY-MM-DD. */
export function localToday(): string {
    const d = new Date()
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
}

export interface CoachAction {
    type: "food" | "workout" | "weight" | "profile" | "memory"
    summary: string
}

export interface CoachMessage {
    id: number | string
    role: "user" | "assistant"
    text: string
    actions: CoachAction[]
    has_image: boolean
    /** Local preview of a photo sent in this session (not stored on the server). */
    preview?: string
}

export interface CoachMemory {
    id: number
    note: string
}

export interface WeekStats {
    workouts: number
    volume_kg: number
    sets: number
    days_logged: number
    avg_calories: number | null
    avg_protein: number | null
}

export interface ProgressSummary {
    today: string
    days: number
    profile_complete: boolean
    goal: Goal | null
    targets: Targets
    food_today: FoodDay
    planned_workout: TodayWorkout | null
    this_week: WeekStats
    last_week: WeekStats
    logging_streak: number
    weight: {
        latest: { date: string; weight_kg: number } | null
        points: { id: number; date: string; weight_kg: number; trend_kg: number }[]
        change_kg: number | null
    }
    daily_food: { date: string; calories: number | null; protein: number | null; carbs: number | null; fat: number | null }[]
    weekly_workouts: { week_start: string; workouts: number; volume_kg: number }[]
    recent_workouts: { id: number; date: string; name: string; volume_kg: number; total_sets: number }[]
    lifts: {
        exercise_id: number
        name: string
        sessions: number
        best_e1rm: number
        best_date: string
        history: { date: string; e1rm: number }[]
        change_e1rm: number | null
    }[]
}
