/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
      colors: {
        brand: {
          mint: '#00B386',
          mintDark: '#009E76',
          mintLight: '#E5F8F3',
          indigo: '#5367FF',
          indigoLight: '#EEF0FF',
          coral: '#EB5B3C',
          amber: '#F59E0B',
        },
      },
      boxShadow: {
        card: '0 1px 3px 0 rgba(16, 24, 40, 0.04), 0 1px 2px -1px rgba(16, 24, 40, 0.03)',
        elevated: '0 10px 25px -5px rgba(16, 24, 40, 0.08), 0 4px 10px -4px rgba(16, 24, 40, 0.04)',
      },
    },
  },
  plugins: [],
}
