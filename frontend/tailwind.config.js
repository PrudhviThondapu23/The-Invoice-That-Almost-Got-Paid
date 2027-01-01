/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          950: '#081826',
          900: '#0F2942',
          800: '#163A5B',
          700: '#1E4E79',
          100: '#E8EFF6',
          50: '#F4F7FA',
        },
        teal: {
          700: '#0F766E',
          600: '#0D9488',
          50: '#F0FDFA',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
};
