/// <reference types="next" />
/// <reference types="next/image-types/global" />

// Takes the place of `next-env.d.ts`, which Next writes by itself and
// tsconfig.json leaves out. Since there is a `pages/` folder, that one says
// `useSearchParams()`, `usePathname()` and `useParams()` can be null, for
// components shared by both routers. The only page there, the window of the
// website chat, uses none of them; the panel lives in `app/`, where they
// never are.
