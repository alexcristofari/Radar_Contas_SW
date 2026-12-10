/** Cliente API REST e utilitários de formatação para o frontend modular. */

export const esc = s =>
  String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export const fmtBRL = v =>
  v == null ? "A combinar" : "R$ " + Math.round(Number(v)).toLocaleString("pt-BR");

export const fmtUSD = v =>
  v == null ? "—" : "US$ " + Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 0 });

export const safeUrl = u => {
  let s = String(u || "").trim();
  if (!s) return "";
  if (s.startsWith("//")) s = "https:" + s;
  else if (!s.startsWith("http://") && !s.startsWith("https://") && s.includes(".")) s = "https://" + s;
  return (s.toLowerCase().startsWith("https://") || s.toLowerCase().startsWith("http://")) ? s : "";
};

export const shortOrigin = o =>
  String(o || "")
    .replace(/WhatsApp \(SÓ VENDAS 1! MERCADO SWBR\)/g, "WPP Só Vendas")
    .replace(/WhatsApp \(SW - \(Trocas e Vendas\) 1\)/g, "WPP SW Trocas")
    .replace(/WhatsApp \(Trocas\/Vendas SW SHOP - 2\)/g, "WPP SW Shop")
    .replace(/WhatsApp \(MERCADO SWBR\)/g, "WPP Mercado");

export function relHours(hrs) {
  if (hrs == null) return "—";
  if (hrs < 1 / 60) return "agora";
  if (hrs < 1) return `há ${Math.max(1, Math.round(hrs * 60))}m`;
  if (hrs < 48) return `há ${Math.round(hrs)}h`;
  return `há ${Math.round(hrs / 24)}d`;
}

export function wppLink(a) {
  const m = String(a.vendedores || "").match(/(?:\+?55)?\s*\(?(\d{2})\)?\s*(9?\d{4})[-\s]?(\d{4})/);
  if (!m) return "";
  const msg = `Opa! Ainda está disponível a conta de ${a.qtd_lds || ""} LDs (${a.lds_texto || ""})? Pago no PIX agora com mid.`.slice(0, 180);
  return `https://wa.me/55${m[1]}${m[2]}${m[3]}?text=${encodeURIComponent(msg)}`;
}

export function wppPartnerLink(vendedor) {
  const m = String(vendedor || "").match(/(?:\+?55)?\s*\(?(\d{2})\)?\s*(9?\d{4})[-\s]?(\d{4})/);
  if (!m) return "";
  const msg = "Opa! Vi que vc posta contas boas de SW. Quando entrar alguma 5+ LDs ou Lucifer barata, me manda no PV que pago PIX na hora com mid!";
  return `https://wa.me/55${m[1]}${m[2]}${m[3]}?text=${encodeURIComponent(msg)}`;
}

export function showToast(msg, isErr = false) {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const el = document.createElement("div");
  el.className = "toast" + (isErr ? " err" : "");
  el.textContent = msg;
  root.appendChild(el);
  setTimeout(() => { el.remove(); }, 2800);
}

export async function copyText(txt, label = "Copiado") {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(String(txt || ""));
    }
    showToast(`${label} copiado!`);
  } catch {
    showToast("Não foi possível copiar automaticamente", true);
  }
}

export async function apiJson(url, method = "GET", body = null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body != null) opts.body = JSON.stringify(body);
  const resp = await fetch(url, opts);
  const data = await resp.json();
  if (!resp.ok || data.ok === false) {
    throw new Error(data.error || `HTTP ${resp.status}`);
  }
  return data;
}
