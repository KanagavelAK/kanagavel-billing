import { z } from "zod";

// Otherwise zod tries new Function(), which the app's security policy refuses (and the browser
// logs as an error) on every page load. Its fallback is just as correct for forms this small.
z.config({ jitless: true });
