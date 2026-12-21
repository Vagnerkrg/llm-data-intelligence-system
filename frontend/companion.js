"use strict";
// Acompanhante do celular (gaps #346): a sessao do aparelho e gerada
// aqui, fica somente na memoria desta pagina e viaja apenas no
// header X-Companion-Token. Nada de token/senha em armazenamento
// do navegador, URL ou log. Ao fechar/recarregar, pareie de novo.
const $ = (s) => document.querySelector(s);
let tokenAparelho = null;
let contexto = "personal";

function aviso(texto) { $("#aviso").textContent = texto || ""; }
function erro(texto) {
  const el = $("#erro");
  el.textContent = texto || "";
  el.hidden = !texto;
}
async function chamar(url, opcoes = {}) {
  const headers = { "Content-Type": "application/json" };
  if (tokenAparelho) headers["X-Companion-Token"] = tokenAparelho;
  const resposta = await fetch(url, { headers, ...opcoes });
  let dados = {};
  try { dados = await resposta.json(); } catch (_) { /* sem corpo */ }
  if (!resposta.ok) {
    const e = new Error("falha");
    e.status = resposta.status;
    throw e;
  }
  return dados;
}
async function gerarSessao() {
  const bytes = new Uint8Array(32);
  crypto.getRandomValues(bytes);
  const token = [...bytes]
    .map((b) => b.toString(16).padStart(2, "0")).join("");
  const digest = await crypto.subtle.digest(
    "SHA-256", new TextEncoder().encode(token));
  const hash = [...new Uint8Array(digest)]
    .map((b) => b.toString(16).padStart(2, "0")).join("");
  return { token, hash };
}

$("#form-parear").addEventListener("submit", async (ev) => {
  ev.preventDefault(); erro("");
  const dados = new FormData(ev.target);
  let pairingId = (dados.get("pairing_id") || "").trim();
  let credencial = (dados.get("manual_code") || "").trim();
  const payload = (dados.get("payload") || "").trim();
  if (payload) {
    try {
      const parsed = JSON.parse(payload);
      pairingId = parsed.pairing_id || pairingId;
      credencial = parsed.token || credencial;
    } catch (_) {
      erro("Conteúdo do convite não reconhecido. Cole o conteúdo completo gerado no PC.");
      return;
    }
  }
  if (!pairingId || !credencial) {
    erro("Cole o conteúdo do convite ou digite o código do pareamento e o código manual.");
    return;
  }
  try {
    const sessao = await gerarSessao();
    const corpo = await chamar("/api/v1/companion/claim", {
      method: "POST",
      body: JSON.stringify({
        pairing_id: pairingId,
        credential: credencial,
        device_name: dados.get("device_name"),
        session_hash: sessao.hash,
      }),
    });
    tokenAparelho = sessao.token;
    contexto = corpo.context || contexto;
    ev.target.reset();
    $("#estado").textContent =
      "Aguardando confirmação no PC. Aprove este aparelho lá e toque em verificar.";
    $("#verificar").hidden = false;
    aviso("Solicitação enviada. Confirme no PC para ativar.");
  } catch (_) {
    erro("Convite inválido, expirado ou já utilizado. Gere um novo no PC.");
  }
});

async function verificar() {
  erro("");
  try {
    const corpo = await chamar("/api/v1/companion/status");
    if (corpo.state === "online") {
      contexto = corpo.context || contexto;
      $("#estado").textContent = "Conectado ao seu PC.";
      $("#area-pergunta").hidden = false;
      $("#verificar").hidden = true;
      aviso("Pareamento ativo. Já pode perguntar aos seus dados.");
    } else {
      $("#estado").textContent = "Aguardando confirmação no PC.";
      aviso("Ainda aguardando a aprovação no PC.");
    }
  } catch (_) {
    $("#estado").textContent = "Pareamento não ativo.";
    $("#area-pergunta").hidden = true;
    erro("Pareamento recusado, revogado ou expirado. Gere um novo convite no PC.");
  }
}
$("#verificar").addEventListener("click", verificar);

$("#form-pergunta").addEventListener("submit", async (ev) => {
  ev.preventDefault(); erro("");
  const dados = new FormData(ev.target);
  try {
    const corpo = await chamar("/api/v1/companion/ask", {
      method: "POST",
      body: JSON.stringify({
        question: dados.get("question"), context: contexto }),
    });
    $("#resposta-texto").textContent = corpo.answer;
    const fontes = $("#resposta-fontes");
    fontes.replaceChildren();
    corpo.sources.forEach((f) => {
      const item = document.createElement("li");
      item.textContent = f.source + " — " + f.detail;
      fontes.append(item);
    });
    $("#resposta").hidden = false;
    aviso("");
  } catch (e) {
    if (e.status === 404) {
      erro("Envie uma planilha no app antes de perguntar pelo celular.");
    } else {
      erro("Não foi possível responder agora. Confira se o PC está ligado e pareado.");
    }
  }
});

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/app/service-worker.js").catch(() => {});
}
