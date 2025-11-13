/** @type {import('tailwindcss').Config} */
export default {
	content: ['./index.html', './**/*.{ts,tsx}', '!./node_modules/**/*'],
	theme: {
		extend: {
			fontFamily: {
				sans: ['"Vazirmatn"', 'ui-sans-serif', 'system-ui'],
			},
		},
	},
	plugins: [],
};