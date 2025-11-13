# Third-Party Notices

Finance-AI builds on several open-source projects. The following list highlights the main dependencies that are distributed with, or required to build, the public snapshot. Refer to the upstream projects for the complete license texts.

| Component | License | Source |
|-----------|---------|--------|
| React | MIT | https://github.com/facebook/react/blob/main/LICENSE |
| React DOM | MIT | https://github.com/facebook/react/blob/main/LICENSE |
| React Router DOM | MIT | https://github.com/remix-run/react-router/blob/main/LICENSE.md |
| Vite | MIT | https://github.com/vitejs/vite/blob/main/LICENSE |
| Vitest | MIT | https://github.com/vitest-dev/vitest/blob/main/LICENSE |
| Tailwind CSS | MIT | https://github.com/tailwindlabs/tailwindcss/blob/master/LICENSE |
| @google/genai | Proprietary (Google AI Studio Terms) | https://ai.google.dev/gemini-api/terms |
| Playwright | Apache-2.0 | https://github.com/microsoft/playwright/blob/main/LICENSE |
| ESLint & @typescript-eslint | MIT | https://github.com/eslint/eslint/blob/main/LICENSE |
| TypeScript | Apache-2.0 | https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt |
| License Checker | BSD-3-Clause | https://github.com/davglass/license-checker/blob/master/LICENSE |

Additional dependencies are pulled via `npm` and retain their upstream licenses. See the lockfiles (`package-lock.json` / `pnpm-lock.yaml`) for the precise versions in use. No modifications were made to the third-party packages; each remains subject to its original license.

Run `npx license-checker --production --summary` before each release and archive the output with your release notes to document compliance.

If you distribute binaries or a hosted service based on this project, ensure customer-facing terms acknowledge these third-party components and comply with the respective licenses.
