/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        paper: '#f6f4ee', ink: { DEFAULT: '#14201b', 700: '#2c3a33', 500: '#52615a', 400: '#76847d', 300: '#a3aea8', 200: '#d6dcd8', 100: '#e8ece9' },
        brand: { 50: '#ecf6f1', 100: '#d3ebe0', 200: '#a8d6c1', 500: '#1f8a64', 600: '#17704f', 700: '#125a40', 800: '#0e4632', 900: '#0a3325' },
        gold: { 100: '#f8efd2', 500: '#b8860b', 700: '#7d5a06' },
      },
      fontFamily: { sans: ['"Inter"', 'system-ui', 'sans-serif'], display: ['"Fraunces"', 'Georgia', 'serif'] },
      boxShadow: { card: '0 1px 2px rgba(20,32,27,.05), 0 1px 3px rgba(20,32,27,.06)', pop: '0 12px 32px rgba(20,32,27,.18)' },
    },
  },
  plugins: [],
};
