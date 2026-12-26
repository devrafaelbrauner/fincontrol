import { useEffect, useState } from "react";
import { api, hojeISO } from "../api";
import { IcMais } from "../components/icones";
import LembreteLinha from "../components/LembreteLinha";
import LembreteModal from "../components/LembreteModal";
import { useAtualizacao } from "../estado";
import { compararLembretes, separarHoje, type Lembrete } from "../lembretes";

type Grupo = { titulo: string; itens: Lembrete[]; mostrarData?: boolean; atrasado?: boolean };

function agrupar(abertos: Lembrete[]): Grupo[] {
  const hoje = hojeISO();
  const { atrasados, comHora, semHora } = separarHoje(abertos, hoje);
  return [
    { titulo: "Atrasados", itens: atrasados, mostrarData: true, atrasado: true },
    { titulo: "Hoje", itens: [...comHora, ...semHora] },
    { titulo: "Próximos", itens: abertos.filter((l) => l.data && l.data > hoje).sort(compararLembretes), mostrarData: true },
    { titulo: "Sem data", itens: abertos.filter((l) => !l.data) },
  ];
}

export default function Lembretes() {
  const { versao } = useAtualizacao();
  const [verConcluidos, setVerConcluidos] = useState(false);
  // A resposta guarda de qual visão veio: trocar de visão mostra o esqueleto,
  // mas revalidar a mesma lista não pisca a tela.
  const [resposta, setResposta] = useState<{ concluidos: boolean; itens: Lembrete[] } | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [formAberto, setFormAberto] = useState(false);
  const [edit, setEdit] = useState<Lembrete | null>(null);

  useEffect(() => {
    let vivo = true;
    api<Lembrete[]>(verConcluidos ? "/lembretes?concluidos=1" : "/lembretes")
      .then((itens) => {
        if (!vivo) return;
        setResposta({ concluidos: verConcluidos, itens });
        setErro(null);
      })
      .catch((err: Error) => { if (vivo) setErro(err.message); });
    return () => { vivo = false; };
  }, [verConcluidos, versao]);

  const abrirForm = (l: Lembrete | null) => { setEdit(l); setFormAberto(true); };

  // O filtro cobre o snapshot offline: concluir ou reabrir sem internet muda só
  // o campo `concluido` da linha em cache.
  const itens = resposta?.concluidos === verConcluidos
    ? resposta.itens.filter((l) => (l.concluido === true) === verConcluidos)
    : null;

  const linha = (l: Lembrete, g?: Grupo) => (
    <LembreteLinha key={l.id} lembrete={l} aoEditar={abrirForm}
      mostrarData={g ? g.mostrarData : true} atrasado={g?.atrasado} />
  );

  return (
    <>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "1rem", flexWrap: "wrap" }}>
        <p className="sub">Afazeres com data, horário e repetição opcionais.</p>
        <button className="btn btn-primario" onClick={() => abrirForm(null)}><IcMais />Novo lembrete</button>
      </div>

      <label style={{ display: "flex", alignItems: "center", gap: "0.4rem", marginTop: "0.75rem" }} className="sub">
        <input type="checkbox" checked={verConcluidos} onChange={(e) => setVerConcluidos(e.target.checked)} />
        Mostrar concluídos
      </label>

      {erro && <p className="erro">{erro}</p>}

      {itens === null ? (
        !erro && <div className="skeleton" style={{ height: 150 }} />
      ) : itens.length === 0 ? (
        <p className="sub">{verConcluidos ? "Nenhum lembrete concluído." : "Nenhum lembrete. Crie o primeiro."}</p>
      ) : verConcluidos ? (
        <div className="secao">{itens.map((l) => linha(l))}</div>
      ) : (
        agrupar(itens).filter((g) => g.itens.length > 0).map((g) => (
          <section key={g.titulo} className="secao" aria-label={g.titulo}>
            <div className="secao-regua"><h3 className="secao-titulo">{g.titulo}</h3></div>
            {g.itens.map((l) => linha(l, g))}
          </section>
        ))
      )}

      <LembreteModal aberto={formAberto} aoFechar={() => setFormAberto(false)} lembrete={edit} />
    </>
  );
}
