// The FastAPI access token travels in the NextAuth user, JWT and session.
import "next-auth"
import "next-auth/jwt"

declare module "next-auth" {
    interface User {
        accessToken?: string
    }
    interface Session {
        accessToken?: string
    }
}

declare module "next-auth/jwt" {
    interface JWT {
        accessToken?: string
    }
}
