import "@testing-library/jest-dom/vitest";
// Every language registered, as on the server: tests render in any of them.
import "@/lib/i18n/dictionaries";
import { configure } from "@testing-library/react";

configure({ asyncUtilTimeout: 4000 });
