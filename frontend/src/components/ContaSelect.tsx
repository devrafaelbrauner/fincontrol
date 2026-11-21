import { useEffect, useState } from "react";
import { api } from "../api";

/** A conta como vem da listagem — só o que o seletor precisa. */
export type ContaOpcao = { id: number; banco: string; nome: string; tipo: string; ativa: boolean };

/**
 * Seletor opcional de conta para formulários de lançamento (migration 021).
 *
 * Quem carrega a lista é a página, não o componente: numa tabela com um
 * seletor por linha, cada instância buscaria /contas-bancarias de novo e o
 * "opcional" sairia caro. O pai busca uma vez e repassa as opções.
 *
 * "— sem conta —" devolve `null` de propósito: desvincular é uma ação, não
 * ausência de escolha, e o PATCH precisa mandar o null explícito para o campo.
 */
export default function ContaSelect({
  contas, value, onChange, disabled = false, labelId, ariaLabel,
}: {
  contas: ContaOpcao[];
  value: number | null;
  onChange: (id: number | null) => void;
  disabled?: boolean;
  labelId?: string;
  ariaLabel?: string;
}) {
  return (
    <select
      id={labelId}
      aria-label={ariaLabel ?? "Conta do lançamento"}
      value={value ?? ""}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
      style={{ padding: "0.3rem 0.5rem", fontSize: "0.82rem" }}
    >
      <option value="">— sem conta —</option>
      {contas.map((c) => <option key={c.id} value={c.id}>{c.nome} · {c.banco}</option>)}
    </select>
  );
}

/** Busca as contas ativas para os seletores. Falhou, devolve lista vazia em
 *  silêncio: o seletor fica só com "sem conta" e o formulário segue útil —
 *  conta é vínculo opcional, nada justifica travar um lançamento por causa de
 *  uma listagem que não veio. */
export function useContasAtivas(aberto = true): ContaOpcao[] {
  const [contas, setContas] = useState<ContaOpcao[]>([]);
  useEffect(() => {
    if (!aberto) return;
    api<{ itens: ContaOpcao[] }>("/contas-bancarias")
      .then((r) => setContas(r.itens.filter((c) => c.ativa)))
      .catch(() => setContas([]));
  }, [aberto]);
  return contas;
}
