"use strict";
// Sessao somente pelo cookie HttpOnly do servidor: nenhum token ou
// senha e guardado no navegador, em URL ou em log.
const $ = (s) => document.querySelector(s);
let contextoAtual = "personal";

function aviso(texto) { $("#aviso").textContent = texto || ""; }
function erro(texto) {
  const el = $("#erro");
  el.textContent = texto || "";
  el.hidden = !texto;
}
async function chamar(url, opcoes = {}) {
  const resposta = await fetch(url, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(opcoes.headers || {}) },
    ...opcoes,
  });
  let dados = {};
  try { dados = await resposta.json(); } catch (_) { /* sem corpo */ }
  if (!resposta.ok) {
    const e = new Error("falha");
    e.status = resposta.status;
    e.dados = dados;
    throw e;
  }
  return dados;
}
function ocupado(form, sim) {
  form.querySelectorAll("button").forEach((b) => { b.disabled = sim; });
  if (sim) aviso("Carregando…");
}
function mostrarDemo(demo) {
  const area = $("#area-demo");
  if (!demo) { area.hidden = true; return; }
  area.hidden = false;
  const fim = new Date(demo.expires_at * 1000)
    .toLocaleDateString("pt-BR");
  $("#demo-uso").textContent = demo.active
    ? "Demonstração de 15 dias até " + fim + ": restam " +
      demo.uploads_remaining + " de 3 uploads e " +
      demo.questions_remaining + " de 30 perguntas. Arquivo de " +
      "até 30 MB, 1 acesso e 1 celular pareado. Excluir planilha " +
      "não devolve crédito de upload."
    : "Sua demonstração de 15 dias terminou em " + fim +
      ". Assine um plano para continuar.";
}
function mensagemErro(e, padrao) {
  const detalhe = e.dados && (e.dados.error || e.dados.detail);
  if (detalhe && detalhe.message &&
      (e.status === 403 || e.status === 422)) {
    return detalhe.message;
  }
  if (e.status === 401) return "Sessão expirada ou dados inválidos. Entre novamente.";
  if (e.status === 409) return "Não foi possível concluir. Confira os dados ou entre na conta.";
  if (e.status === 422) return "Confira os campos e o arquivo enviado.";
  if (e.status === 429) return "Muitas tentativas. Aguarde um minuto e tente de novo.";
  if (e.status === 404) return "Envie uma planilha antes de perguntar.";
  return padrao;
}

document.querySelectorAll("[data-aba]").forEach((botao) => {
  botao.addEventListener("click", () => {
    document.querySelectorAll("[data-aba]").forEach((b) =>
      b.setAttribute("aria-selected", String(b === botao)));
    ["entrar", "cadastrar", "recuperar", "verificar", "admin"].forEach((nome) => {
      $("#form-" + nome).hidden = nome !== botao.dataset.aba;
    });
    erro("");
  });
});

async function atualizarSessao() {
  try {
    const eu = await chamar("/api/v1/auth/me");
    $("#sessao-info").textContent =
      "Conectado: " + eu.email + " (" + eu.account + ")" +
      (eu.email_verified ? " · e-mail verificado" : "");
    $("#sair").hidden = false;
    mostrarDemo(eu.demo);
    $("#area-auth").hidden = true;
    $("#area-dados").hidden = false;
    $("#area-celular").hidden = false;
    await listarDatasets();
    await atualizarCelular();
  } catch (_) {
    $("#sessao-info").textContent = "";
    $("#sair").hidden = true;
    mostrarDemo(null);
    $("#area-auth").hidden = false;
    $("#area-dados").hidden = true;
    $("#area-celular").hidden = true;
  }
}
async function listarDatasets() {
  try {
    const dados = await chamar(
      "/api/v1/app/datasets?context=" + contextoAtual);
    const lista = $("#lista-datasets");
    lista.replaceChildren();
    dados.datasets.forEach((d) => {
      const item = document.createElement("li");
      item.textContent = d.source + " · " + d.rows_kept +
        " linhas · colunas: " + d.columns.join(", ");
      lista.append(item);
    });
  } catch (_) { /* lista e complementar */ }
}

$("#form-entrar").addEventListener("submit", async (ev) => {
  ev.preventDefault(); erro("");
  const form = ev.target, dados = new FormData(form);
  ocupado(form, true);
  try {
    await chamar("/api/v1/auth/login", { method: "POST", body: JSON.stringify({
      email: dados.get("email"), password: dados.get("password") }) });
    form.reset(); aviso("Login realizado.");
    await async function atualizarAdmin() {
  try {
    const dados = await chamar("/api/v1/auth/admin/tools");
    $("#area-admin").hidden = false;
    $("#admin-uso").textContent =
      "Contas: " + dados.accounts + " · usuários: " + dados.users +
      " · demonstrações ativas: " + dados.demo_active + " de " +
      dados.demo_accounts + " · limites da demonstração: " +
      dados.demo_limits.days + " dias, " + dados.demo_limits.uploads +
      " uploads, " + dados.demo_limits.questions + " perguntas. " +
      "Sem leitura de planilhas/respostas de clientes.";
    await listarClientesAdmin("");
  } catch (_) { $("#area-admin").hidden = true; }
}
async function listarClientesAdmin(busca) {
  const dados = await chamar(
    "/api/v1/auth/admin/clients?limit=50&q=" +
    encodeURIComponent(busca));
  const lista = $("#admin-clientes");
  lista.replaceChildren();
  dados.clients.forEach((c) => {
    const li = document.createElement("li");
    li.textContent = (c.name || c.email) + " · " + c.email +
      (c.company ? " · " + c.company : "") + " · " + c.status +
      (c.demo ? " · uploads " + c.demo.uploads_used + "/3" +
        " · perguntas " + c.demo.questions_used + "/30" : "");
    lista.append(li);
  });
}
$("#admin-buscar").addEventListener("click", async () => {
  try { await listarClientesAdmin($("#admin-busca").value); }
  catch (_) { erro("Não foi possível listar clientes."); }
});
$("#form-admin").addEventListener("submit", async (ev) => {
  ev.preventDefault(); erro("");
  const form = ev.target, dados = new FormData(form);
  ocupado(form, true);
  try {
    await chamar("/api/v1/auth/admin/login", { method: "POST",
      body: JSON.stringify({ email: dados.get("email"),
        password: dados.get("password") }) });
    form.reset(); aviso("Acesso de dono realizado.");
    await atualizarAdmin();
  } catch (e) { erro("Dados de dono inválidos."); }
  finally { ocupado(form, false); }
});
$("#admin-sair").addEventListener("click", async () => {
  try {
    await chamar("/api/v1/auth/admin/logout",
      { method: "POST", body: "{}" });
  } catch (_) { /* sessao ja encerrada */ }
  await atualizarAdmin();
});

atualizarSessao();
atualizarAdmin();
  } catch (e) { erro(mensagemErro(e, "Não foi possível entrar.")); }
  finally { ocupado(form, false); }
});

const tipoConta = $("#tipo-conta");
function ajustarEmpresa() {
  const empresa = tipoConta.value === "empresa";
  $("#campo-empresa").required = empresa;
  $("#empresa-obrigatoria").textContent = empresa
    ? "(obrigatória para conta empresa)"
    : "(opcional para conta pessoal)";
}
tipoConta.addEventListener("change", ajustarEmpresa);
ajustarEmpresa();

$("#form-cadastrar").addEventListener("submit", async (ev) => {
  ev.preventDefault(); erro("");
  const form = ev.target, dados = new FormData(form);
  if (dados.get("password") !== dados.get("password_confirmation")) {
    erro("A confirmação de senha não confere."); return;
  }
  if (!dados.get("terms_accepted")) {
    erro("Aceite os termos de uso e a política de privacidade.");
    return;
  }
  const headers = {};
  if (dados.get("account_key")) headers["X-API-Key"] = dados.get("account_key");
  ocupado(form, true);
  try {
    await chamar("/api/v1/auth/register", { method: "POST", headers,
      body: JSON.stringify({ account: dados.get("account"),
        email: dados.get("email"), password: dados.get("password"),
        password_confirmation: dados.get("password_confirmation"),
        name: dados.get("name"), company: dados.get("company"),
        account_type: dados.get("account_type"),
        terms_accepted: true }) });
    form.reset(); ajustarEmpresa();
    aviso("Conta criada. Demonstração de 15 dias iniciada: " +
      "3 uploads e 30 perguntas. Agora entre com seu e-mail e senha.");
  } catch (e) { erro(mensagemErro(e, "Não foi possível cadastrar.")); }
  finally { ocupado(form, false); }
});

async function solicitar(form, url, sucesso) {
  erro("");
  const dados = new FormData(form);
  ocupado(form, true);
  try {
    await chamar(url, { method: "POST",
      body: JSON.stringify({ email: dados.get("email") }) });
    aviso(sucesso);
  } catch (e) { erro(mensagemErro(e, "Não foi possível solicitar.")); }
  finally { ocupado(form, false); }
}
$("#form-recuperar").addEventListener("submit", (ev) => {
  ev.preventDefault();
  solicitar(ev.target, "/api/v1/auth/password-reset/request",
    "Se existir uma conta com esse e-mail, as instruções foram enviadas.");
});
$("#form-verificar").addEventListener("submit", (ev) => {
  ev.preventDefault();
  solicitar(ev.target, "/api/v1/auth/email-verification/request",
    "Se a verificação for necessária, as instruções foram enviadas.");
});
$("#confirmar-recuperacao").addEventListener("click", async () => {
  const form = $("#form-recuperar"), dados = new FormData(form);
  erro(""); ocupado(form, true);
  try {
    await chamar("/api/v1/auth/password-reset/confirm", { method: "POST",
      body: JSON.stringify({ token: dados.get("token"),
        new_password: dados.get("new_password") }) });
    form.reset(); aviso("Senha trocada. Entre com a nova senha.");
    await atualizarSessao();
  } catch (e) { erro("Código inválido ou expirado, ou senha fora do padrão."); }
  finally { ocupado(form, false); }
});
$("#confirmar-verificacao").addEventListener("click", async () => {
  const form = $("#form-verificar"), dados = new FormData(form);
  erro(""); ocupado(form, true);
  try {
    await chamar("/api/v1/auth/email-verification/confirm", { method: "POST",
      body: JSON.stringify({ token: dados.get("token") }) });
    form.reset(); aviso("E-mail verificado.");
  } catch (e) { erro("Código inválido ou expirado."); }
  finally { ocupado(form, false); }
});

$("#sair").addEventListener("click", async () => {
  try { await chamar("/api/v1/auth/logout", { method: "POST", body: "{}" }); }
  catch (_) { /* sessao ja encerrada */ }
  aviso("Sessão encerrada.");
  await atualizarSessao();
});

$("#form-upload").addEventListener("submit", async (ev) => {
  ev.preventDefault(); erro("");
  const form = ev.target, dados = new FormData(form);
  const arquivo = dados.get("arquivo");
  if (arquivo.size > 30 * 1024 * 1024) {
    erro("Arquivo acima do limite de 30 MB."); return;
  }
  contextoAtual = dados.get("context");
  ocupado(form, true);
  try {
    const url = "/api/v1/app/datasets?context=" + contextoAtual +
      "&learn=" + (dados.get("learn") ? "1" : "0");
    const resposta = await fetch(url, { method: "POST",
      credentials: "same-origin",
      headers: { "X-Filename": arquivo.name,
                 "Content-Type": "application/octet-stream" },
      body: arquivo });
    const corpo = await resposta.json().catch(() => ({}));
    if (!resposta.ok) {
      const e = new Error("falha"); e.status = resposta.status;
      e.dados = corpo; throw e;
    }
    mostrarDemo(corpo.demo);
    $("#resumo-upload").textContent = "Planilha recebida: " + corpo.source +
      " · " + corpo.rows_kept + " linhas tratadas · colunas: " +
      corpo.columns.join(", ") +
      (corpo.learned ? " · aprendizado isolado atualizado" : "");
    aviso("Upload concluído. Agora pergunte aos seus dados.");
    await listarDatasets();
  } catch (e) {
    if (e.status === 401) await atualizarSessao();
    erro(mensagemErro(e, "Não foi possível enviar a planilha."));
  } finally { ocupado(form, false); }
});

$("#form-pergunta").addEventListener("submit", async (ev) => {
  ev.preventDefault(); erro("");
  const form = ev.target, dados = new FormData(form);
  ocupado(form, true);
  try {
    const corpo = await chamar("/api/v1/app/ask", { method: "POST",
      body: JSON.stringify({ question: dados.get("question"),
        context: contextoAtual }) });
    $("#resposta-texto").textContent = corpo.answer;
    const fontes = $("#resposta-fontes");
    fontes.replaceChildren();
    corpo.sources.forEach((f) => {
      const item = document.createElement("li");
      item.textContent = f.source + " — " + f.detail;
      fontes.append(item);
    });
    mostrarDemo(corpo.demo);
    $("#resposta").hidden = false;
    aviso("");
  } catch (e) {
    if (e.status === 401) await atualizarSessao();
    erro(mensagemErro(e, "Não foi possível responder agora."));
  } finally { ocupado(form, false); }
});

atualizarSessao();

// --- Conectar celular (pareamento QR, gaps #346) ---
async function atualizarCelular() {
  try {
    const pend = await chamar("/api/v1/companion/pending");
    const lista = $("#lista-pendentes");
    lista.replaceChildren();
    pend.pending.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item.device + " · " + item.context + " ";
      const aprovar = document.createElement("button");
      aprovar.type = "button"; aprovar.textContent = "Aprovar";
      aprovar.addEventListener("click", async () => {
        await chamar("/api/v1/companion/invites/" + item.pairing_id +
          "/approve", { method: "POST", body: "{}" });
        aviso("Aparelho aprovado."); await atualizarCelular();
      });
      const recusar = document.createElement("button");
      recusar.type = "button"; recusar.textContent = "Recusar";
      recusar.addEventListener("click", async () => {
        await chamar("/api/v1/companion/invites/" + item.pairing_id +
          "/reject", { method: "POST", body: "{}" });
        aviso("Aparelho recusado."); await atualizarCelular();
      });
      li.append(aprovar, recusar);
      lista.append(li);
    });
    const devs = await chamar("/api/v1/companion/devices");
    const aparelhos = $("#lista-aparelhos");
    aparelhos.replaceChildren();
    devs.devices.forEach((d) => {
      const li = document.createElement("li");
      li.textContent = d.name + " · " + d.context +
        (d.revoked ? " · revogado" : " · ativo") + " ";
      if (!d.revoked) {
        const revogar = document.createElement("button");
        revogar.type = "button"; revogar.textContent = "Revogar";
        revogar.addEventListener("click", async () => {
          await chamar("/api/v1/companion/devices/" + d.device_id,
            { method: "DELETE" });
          aviso("Aparelho revogado."); await atualizarCelular();
        });
        li.append(revogar);
      }
      aparelhos.append(li);
    });
  } catch (_) { /* area complementar */ }
}
$("#gerar-convite").addEventListener("click", async () => {
  erro("");
  try {
    const convite = await chamar("/api/v1/companion/invites", {
      method: "POST",
      body: JSON.stringify({ context: contextoAtual }) });
    $("#convite-payload").value = convite.qr_payload;
    $("#convite-id").textContent = convite.pairing_id;
    $("#convite-manual").textContent = convite.manual_code;
    $("#convite-expira").textContent = "Expira em " +
      new Date(convite.expires_at * 1000).toLocaleTimeString("pt-BR") +
      ". Uso único; confirme o aparelho aqui após parear.";
    $("#convite").hidden = false;
    aviso("Convite gerado. Use no celular e confirme o aparelho aqui.");
  } catch (e) {
    erro(mensagemErro(e, "Não foi possível gerar o convite."));
  }
});

// Tema comemorativo sazonal discreto (login e tela inicial, PC e
// celular/PWA). Preferencia somente neste aparelho, em cookie sem
// dado sensivel; cliente pode retirar o efeito a qualquer momento.
function temaDaData(agora) {
  const mes = agora.getMonth() + 1, dia = agora.getDate();
  if ((mes === 11 && dia >= 15) || (mes === 12 && dia <= 26)) {
    return "natal";
  }
  if ((mes === 12 && dia >= 27) || (mes === 1 && dia <= 2)) {
    return "ano-novo";
  }
  if (mes === 2 || (mes === 3 && dia <= 5)) return "carnaval";
  if (mes === 6) return "junina";
  if (mes === 10 && dia >= 20) return "halloween";
  return "";
}
function aplicarTema() {
  const tema = temaDaData(new Date());
  const desligado = document.cookie.split("; ").some(
    (c) => c === "pa_tema_comemorativo=off");
  const botao = $("#alternar-tema");
  const faixa = $("#tema-comemorativo");
  if (!tema) { botao.hidden = true; faixa.hidden = true; return; }
  botao.hidden = false;
  if (desligado) {
    document.body.removeAttribute("data-tema");
    faixa.hidden = true;
    botao.textContent = "Ativar tema comemorativo";
  } else {
    document.body.dataset.tema = tema;
    faixa.hidden = false;
    botao.textContent = "Retirar tema comemorativo";
  }
}
$("#alternar-tema").addEventListener("click", () => {
  const desligado = document.cookie.split("; ").some(
    (c) => c === "pa_tema_comemorativo=off");
  document.cookie = "pa_tema_comemorativo=" +
    (desligado ? "on" : "off") +
    "; Max-Age=15552000; Path=/app; SameSite=Lax";
  aplicarTema();
});
aplicarTema();

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/app/service-worker.js").catch(() => {});
}
