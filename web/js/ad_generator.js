/** Gerador 1-clique de Título SEO (<=140 chars), HTML PlayerAuctions, Texto Eldorado/G2G e Guia de Entrega. */
import { esc } from "./api.js";

function srvEnglish(srv) {
  const low = String(srv || "").toLowerCase();
  if (low.includes("europ")) return "EUROPE";
  if (low.includes("asi") || low.includes("ási")) return "ASIA";
  return "GLOBAL";
}

function stripProto(url) {
  const s = String(url || "").trim();
  if (!s) return "COLE_O_LINK_DO_IMGUR_AQUI";
  return s.replace(/^https?:/i, "").replace(/^([^/])/, "//$1");
}

function cleanLdsSummary(ldsText) {
  return String(ldsText || "").replace(/\s+/g, " ").trim();
}

function _buildPlatformTitle(srv, ldCompact, ldSpaced, stage, ldsClean, runeCompact, maxLen) {
  const prefix = `${srv} ${ldCompact} ${stage} `;
  const runePart = runeCompact ? ` | ${runeCompact}` : "";
  const suffix = ` | ${ldSpaced}${runePart} | INSTANT DELIVERY`;
  if (prefix.length + suffix.length + 12 > maxLen) {
    const fallbackSuffix = ` | ${ldSpaced} | INSTANT DELIVERY`;
    const maxB = Math.max(12, maxLen - prefix.length - fallbackSuffix.length);
    const b = ldsClean.length > maxB ? ldsClean.slice(0, maxB - 1).trimEnd() + "." : ldsClean;
    return `${prefix}${b}${fallbackSuffix}`.slice(0, maxLen);
  }
  const maxBody = Math.max(12, maxLen - prefix.length - suffix.length);
  const body = ldsClean.length > maxBody ? ldsClean.slice(0, maxBody - 1).trimEnd() + "." : ldsClean;
  return `${prefix}${body}${suffix}`;
}

export function generateAdBundle(acc) {
  const srv = srvEnglish(acc.servidor);
  const qtd = acc.qtd_lds ? Number(acc.qtd_lds) : null;
  const ldCompact = qtd ? `${qtd}LD` : "MULTI-LD";
  const ldSpaced = qtd ? `${qtd} LD` : "LD";
  const stage = String(acc.estagio || "Mid").toUpperCase();
  const ldsClean = cleanLdsSummary(acc.lds_texto || acc.titulo || "LD5 Account");
  const runeStr = [acc.swift_max ? `Swift +${acc.swift_max}` : "", acc.runas_speed].filter(Boolean).join(" | ") || "Clean runes, ready to farm/RTA";
  const runeCompact = acc.swift_max ? `Swift ${acc.swift_max}` : "";
  const imgurNoProto = stripProto(acc.imgur_url || acc.album_url || "");
  const email = acc.email_dedicado || "COLOQUE_O_EMAIL@alezmail.com";

  // Padrão clássico (<= 140 chars terminando em LD Nat 5) + limites exatos por plataforma (Eldorado 160 / PA 150 / G2G 128)
  const suffix = ` | ${stage} | ${ldSpaced} | INSTANT DELIVERY | LD Nat 5`;
  const prefix = `${srv} ${ldCompact} `;
  const maxBody = Math.max(16, 140 - prefix.length - suffix.length);
  const body = ldsClean.length > maxBody ? ldsClean.slice(0, maxBody - 1).trimEnd() + "." : ldsClean;
  const title = `${prefix}${body}${suffix}`;

  const titleEldorado = _buildPlatformTitle(srv, ldCompact, ldSpaced, stage, ldsClean, runeCompact, 160);
  const titlePa = _buildPlatformTitle(srv, ldCompact, ldSpaced, stage, ldsClean, runeCompact, 150);
  const titleG2g = _buildPlatformTitle(srv, ldCompact, ldSpaced, stage, ldsClean, runeCompact, 128);

  const paHtml = `<div style="box-sizing: border-box; margin: 0px; padding: 20px; border: 0px; font-family: Oswald, Arial, sans-serif; font-size: 14px; background-color: #000000; color: #ffffff;">
<h1 style="margin: 0px 0px 10px; text-align: center; font-size: 42px; line-height: 1.15;"><span style="color: #ff6a00;">SUMMONERS WAR ACCOUNT</span><br /><span>HIGH VALUE &bull; READY TO PLAY</span></h1>
<p style="margin: 0px 0px 24px; text-align: center;">
<span style="display: inline-block; margin: 5px; padding: 9px 15px; border: 1px solid #00e676; background: #071f12; color: #00e676; border-radius: 6px; font-weight: bold; font-size: 17px;">INSTANT DELIVERY 24/7</span>
<span style="display: inline-block; margin: 5px; padding: 9px 15px; background: #ffae00; color: #000000; border-radius: 6px; font-weight: bold; font-size: 17px;">5.0&#9733; &bull; 55+ ORDERS</span>
<span style="display: inline-block; margin: 5px; padding: 9px 15px; border: 1px solid #00eaff; background: #0a0a0a; color: #00eaff; border-radius: 6px; font-weight: bold; font-size: 17px;">100% SAFE &bull; FULL ACCESS</span>
<span style="display: inline-block; margin: 5px; padding: 9px 15px; border: 1px solid #ff3c3c; background: #0a0a0a; color: #ff3c3c; border-radius: 6px; font-weight: bold; font-size: 17px;">7-DAY GUARANTEE</span>
</p>
<p style="margin: 0px 0px 8px; text-align: center; color: #ffcc00; font-size: 20px; font-weight: bold;">FULL ACCOUNT GALLERY (MONSTERS, RUNES &amp; STORAGE)</p>
<p style="margin: 0px 0px 6px; text-align: center;"><span style="padding: 10px 18px; display: inline-block; background: #ff3c3c; color: #ffffff; border-radius: 6px; font-weight: bold; font-size: 18px;">${esc(imgurNoProto)}</span></p>
<p style="margin: 0px 0px 26px; text-align: center; color: #999999; font-size: 15px;">Copy &amp; paste the link above in your browser to view all screenshots</p>
<h3 style="margin: 0px 0px 10px; padding: 0px 0px 4px; border-bottom: 1px solid #222222; color: #ff6a00; font-size: 26px;">ACCOUNT DETAILS</h3>
<p style="margin: 0px 0px 4px; font-size: 20px; line-height: 1.65;"><strong style="color: #ffcc00;">Server:</strong> ${esc(srv)}</p>
<p style="margin: 0px 0px 4px; font-size: 20px; line-height: 1.65;"><strong style="color: #ffcc00;">LD5 (${esc(ldSpaced)}):</strong> ${esc(ldsClean)}</p>
<p style="margin: 0px 0px 4px; font-size: 20px; line-height: 1.65;"><strong style="color: #ffcc00;">Top Rune Sets:</strong> ${esc(runeStr)}</p>
<p style="margin: 0px 0px 10px; font-size: 20px; line-height: 1.65;"><strong style="color: #ffcc00;">Highlights:</strong> Clean Hive account, ready to play</p>
<h3 style="margin: 25px 0px 0px; padding: 0px 0px 4px; border-bottom: 1px solid #222222; color: #ff6a00; font-size: 26px;">DELIVERY PROCESS</h3>
<p style="margin: 16px 0px 0px; padding: 14px 16px 6px; border: 1px solid #00e676; border-bottom: 0px; border-radius: 10px 10px 0px 0px; font-size: 22px; color: #00e676; font-weight: bold;">&gt; INSTANT AUTOMATIC DELIVERY (24/7 &mdash; NO WAITING)</p>
<p style="margin: 0px; padding: 4px 16px; border: 1px solid #00e676; border-top: 0px; border-bottom: 0px; font-size: 19px; line-height: 1.65; color: #dddddd;"><strong style="color: #ffcc00;">1. Buy Anytime:</strong> PlayerAuctions delivers all login credentials automatically right after payment, even if I am offline.</p>
<p style="margin: 0px; padding: 4px 16px; border: 1px solid #00e676; border-top: 0px; border-bottom: 0px; font-size: 19px; line-height: 1.65; color: #dddddd;"><strong style="color: #ffcc00;">2. Full Access Included:</strong> Hive ID + Password AND dedicated email + password (Webmail at <strong style="color: #00eaff;">inbox.purelymail.com</strong>) for the 6-digit Com2uS code.</p>
<p style="margin: 0px; padding: 4px 16px 14px; border: 1px solid #00e676; border-top: 0px; border-radius: 0px 0px 10px 10px; font-size: 19px; line-height: 1.65; color: #dddddd;"><strong style="color: #ffcc00;">3. Secure in 1 Minute:</strong> Log in, grab the code from webmail, and change the Hive email &amp; password to your own personal email immediately.</p>
<h3 style="margin: 25px 0px 10px; padding: 0px 0px 4px; border-bottom: 1px solid #222222; color: #ff6a00; font-size: 26px;">WHY BUY FROM ME</h3>
<p style="margin: 0px 0px 4px; font-size: 20px; line-height: 1.65;">&bull; <strong style="color: #ffcc00;">55+ orders</strong> completed with <strong style="color: #ffcc00;">5.0 rating</strong> and <strong style="color: #ffcc00;">100% positive feedback</strong></p>
<p style="margin: 0px 0px 4px; font-size: 20px; line-height: 1.65;">&bull; Verified seller since 2023 &mdash; ID document check completed</p>
<p style="margin: 0px 0px 4px; font-size: 20px; line-height: 1.65;">&bull; 7-day guarantee &amp; fast after-sale support</p>
<p style="margin: 18px 0px 0px; padding: 12px; border: 1px solid #ff3c3c; text-align: center; border-radius: 8px; font-size: 16px; color: #ff3c3c;">FOR ANY PAYMENT ISSUES, PLEASE CONTACT PLAYERAUCTIONS DIRECTLY.</p>
</div>`;

  // Texto puro sem emojis para Eldorado / G2G (< 2000 chars)
  const plainDesc = `=== SUMMONERS WAR ACCOUNT | HIGH VALUE & READY TO PLAY ===
[ FAST DELIVERY ]  [ 100% SAFE FULL ACCESS ]  [ VERIFIED SELLER SINCE 2023 ]

FULL ACCOUNT GALLERY (Monsters, Runes & Storage):
>> ${imgurNoProto}
(Copy & paste in your browser to see all screenshots)

--------------------------------------------------
ACCOUNT DETAILS
--------------------------------------------------
- Server: ${srv}
- LD5 (${ldSpaced}): ${ldsClean}
- Top Rune Sets: ${runeStr}
- Highlights: Clean Hive account, ready to play

--------------------------------------------------
DELIVERY PROCESS (1-MINUTE TRANSFER)
--------------------------------------------------
1. Full Access Included: You receive the Hive ID & Password + a dedicated email & password (Webmail: inbox.purelymail.com) to get the 6-digit Com2uS verification code right away.
2. Secure in 1 Minute: Log in, grab the verification code from the webmail, and immediately change the Hive email & password to your own personal email.
3. Smooth & Hassle-Free: Everything is pre-linked to a clean dedicated inbox so the ownership transfer is quick and 100% safe.

--------------------------------------------------
WHY BUY FROM ME
--------------------------------------------------
- Experienced & ID-verified Summoners War seller since 2023
- Dedicated email included -- 100% full ownership transferred to you
- Fast responses & helpful after-sale support if you need anything

QUESTIONS OR WANT TO NEGOTIATE?
Send me a message anytime with your questions or offer -- I reply as fast as possible. Don't be shy :)

High demand account -- secure yours now! GLHF!`;

  const deliveryGuide = `Thank you for your purchase! Here are your full account credentials:

=== HIVE ACCOUNT ===
Hive ID: COLOQUE_O_HIVE_ID
Hive Password: COLOQUE_A_SENHA_HIVE
Server: ${srv}

=== DEDICATED EMAIL (FOR COM2US VERIFICATION CODE) ===
Webmail Login URL: //inbox.purelymail.com
Email: ${email}
Email Password: COLOQUE_A_SENHA_EMAIL

=== STEP-BY-STEP TRANSFER GUIDE (1 MINUTE) ===
1. Open Summoners War (or go to //www.withhive.com) and log in with the Hive ID and Password above.
2. When Com2uS sends a 6-digit verification code, open //inbox.purelymail.com in your browser and log in using the Email and Email Password above to read the code.
3. Go to Hive Profile / Account Settings -> change the registered Email to YOUR personal email (a code will be sent to the webmail above to confirm).
4. Change the Hive Password (and set a Secondary Password in-game for extra security).

Need any help? Just message me here — I reply as fast as possible.

After making all the changes to the account, I would really appreciate it if you could confirm delivery and leave a review.
Thanks !! GLHF! :)`;

  return { title, titleEldorado, titlePa, titleG2g, paHtml, plainDesc, deliveryGuide };
}

function _publicHighlights(notas) {
  if (!notas) return [];
  const internalRe = /\b(?:proposta|recusad[oa]|paguei|comprei|lucro|custo|skrill|mid|vendedor|zap|whats|email|conta\s+do|eldorado|playerauctions|g2g|epicnpc)\b/i;
  return String(notas)
    .split(/[|\n]+/)
    .map(s => s.trim())
    .filter(s => s && !internalRe.test(s));
}

export function buildShowcaseEN(inventoryItems) {
  const active = (inventoryItems || [])
    .filter(x => (x.status || "estoque") === "estoque")
    .slice()
    .sort((a, b) => {
      const pa = Number(a.preco_eldorado_usd || a.preco_pa_usd || a.preco_g2g_usd || 0);
      const pb = Number(b.preco_eldorado_usd || b.preco_pa_usd || b.preco_g2g_usd || 0);
      if (pb !== pa) return pb - pa;
      const la = Number(a.qtd_lds || 0);
      const lb = Number(b.qtd_lds || 0);
      if (lb !== la) return lb - la;
      return Number(Boolean(b.tem_lucifer)) - Number(Boolean(a.tem_lucifer));
    });
  if (!active.length) return "";

  const servers = Array.from(new Set(active.map(x => (x.servidor || "Global").trim()).filter(Boolean)));
  const allSameSrv = servers.length === 1;
  const header = allSameSrv
    ? `[WTS] ${servers[0].toUpperCase()} SERVER — HIGH-END LD5 ACCOUNTS`
    : `[WTS] HIGH-END LD5 ACCOUNTS (${servers.join(" / ").toUpperCase()})`;

  const blocks = active.map((it, idx) => {
    const ldsStr = String(it.lds_texto || it.titulo || `${it.qtd_lds || "?"} LD5`).replace(/\s*\+\s*/g, " + ").trim();
    const srvTag = allSameSrv ? "" : ` (${it.servidor || "Global"})`;
    const hasCollab = /\b(?:collab|gandalf|jin|gojo|frieren|tanjiro|nezuko|ezio|geralt|ryu|bison)\b/i.test(ldsStr);
    const label = it.tem_lucifer ? " — Lucifer Combo" : (hasCollab ? " — Collab" : "");
    const lines = [
      `${idx + 1}) ${it.qtd_lds || "?"} LD5${srvTag}${label}`,
      ldsStr,
    ];
    const highlights = _publicHighlights(it.notas);
    if (highlights.length) {
      lines.push(`• ${highlights.join(" | ")}`);
    }
    const rawImg = String(it.imgur_url || "").trim();
    if (rawImg) {
      const galleryUrl = rawImg.startsWith("//")
        ? `https:${rawImg}`
        : (/^https?:\/\//i.test(rawImg) ? rawImg : `https://${rawImg}`);
      lines.push(`Gallery: ${galleryUrl}`);
    }
    return lines.join("\n");
  });

  return `${header}

${blocks.join("\n\n")}

All accounts are clean with full email access.
Comment or DM me with the account number for screenshots & pricing!`;
}
