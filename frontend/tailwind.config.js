/** Tokens carried over from the PHP app's editor.css */
export default {
  content: ['./index.html', './src/**/*.{vue,js}'],
  theme: {
    extend: {
      colors: {
        ui: {
          bg: '#f0f2f5', panel: '#ffffff', border: '#d8dce3', primary: '#3771c8', 'primary-hover': '#2b5ba8',
          text: '#1a1d23', soft: '#5a6070', muted: '#9098a8', danger: '#c0392b', success: '#1a7a4a',
          warning: '#c17d10', input: '#f8f9fb', 'input-border': '#cdd1da',
        },
      },
      fontFamily: {
        sans: ['"Segoe UI"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"Cascadia Code"', '"Fira Code"', 'monospace'],
      },
      fontSize: { base: ['13.5px', '1.45'] },
    },
  },
  plugins: [],
}
