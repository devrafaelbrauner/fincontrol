// Lint do frontend (DEBT-05). Config lint-only: o objetivo é barrar bug real
// (ordem de hooks, dependências de efeito), não impor estilo.
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  // Saídas de build e projetos nativos gerados: não são código nosso.
  { ignores: ["dist/**", "dev-dist/**", "src-tauri/**", "android/**", "ios/**"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: { globals: globals.browser },
    // Só as duas regras clássicas. `reactHooks.configs.recommended` (v7) traz as
    // regras do React Compiler (ex.: set-state-in-effect), que acusam 17 erros no
    // padrão `useEffect(carregar, …)` usado em todas as páginas.
    plugins: { "react-hooks": reactHooks },
    rules: {
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
      // O tsconfig tem lib ES2020: `new Error(msg, { cause })` não tipa (ES2022),
      // então a regra não tem como ser atendida.
      "preserve-caught-error": "off",
      // O prefixo `_` marca o parâmetro ignorado de propósito (ex.: `_opcoes` em Login.test.tsx).
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_", caughtErrorsIgnorePattern: "^_" },
      ],
    },
  },
  // Scripts de build/CI rodam no Node, não no navegador.
  { files: ["scripts/**/*.mjs"], languageOptions: { globals: globals.node } },
);
