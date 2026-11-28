package com.claex.crud.security;

import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.regex.Pattern;

/**
 * Detector multi-camada contra SQL Injection, JavaScript Injection (XSS) e Prototype Pollution.
 *
 * Opera em conjunto com Prepared Statements / Spring Data JPA (defesa em profundidade),
 * avaliando inclusive entradas duplamente codificadas em URL e bytes nulos.
 */
public final class InputThreatDetector {

    private InputThreatDetector() {}

    /** Assinaturas clássicas e avançadas de SQL Injection. */
    private static final Pattern SQLI = Pattern.compile(
            "(?is)("
            + "\\bunion\\b\\s+(all\\s+)?\\bselect\\b"
            + "|['\"`]\\s*(or|and)\\s+['\"`]?[\\w]+['\"`]?\\s*=\\s*['\"`]?[\\w]+"
            + "|['\"`]\\s*(or|and)\\s+\\d+\\s*=\\s*\\d+"
            + "|\\bor\\b\\s+1\\s*=\\s*1\\b"
            + "|['\"`]\\s*(or|and)\\s+(true|false)\\b"
            + "|['\"`]\\s*;?\\s*--"
            + "|;\\s*(drop|delete|insert|update|alter|truncate|create|exec|execute|grant|revoke)\\b"
            + "|\\b(sleep|benchmark|pg_sleep|waitfor\\s+delay|extractvalue|updatexml|load_file)\\s*\\("
            + "|\\binto\\s+(outfile|dumpfile)\\b"
            + "|\\binformation_schema\\b|\\bxp_cmdshell\\b|\\bdbms_pipe\\b"
            + "|0x[0-9a-f]{8,}"
            + "|/\\*.*?\\*/"
            + ")");

    /** Assinaturas de JavaScript Injection / XSS / Prototype Pollution. */
    private static final Pattern XSS = Pattern.compile(
            "(?is)("
            + "<\\s*/?\\s*(script|iframe|object|embed|svg|img|link|meta|style|base|form|body|html|video|audio|math|applet)\\b"
            + "|javascript\\s*:|vbscript\\s*:|data\\s*:\\s*(text/html|application/javascript)"
            + "|<[^>]*\\bon[a-z]+\\s*="
            + "|[\"'`\\s]\\bon[a-z]+\\s*="
            + "|\\b(srcdoc|formaction|xlink:href)\\s*="
            + "|expression\\s*\\(|document\\.(cookie|write|domain)|window\\.location"
            + "|\\beval\\s*\\(|\\bFunction\\s*\\(|String\\.fromCharCode"
            + "|set(Timeout|Interval)\\s*\\(\\s*[\"'`]"
            + "|__proto__|constructor\\s*\\.\\s*prototype"
            + ")");

    private static String urlDecodeSafe(String s) {
        try {
            return URLDecoder.decode(s, StandardCharsets.UTF_8);
        } catch (Exception e) {
            return s;
        }
    }

    private static String unescapeBasicEntities(String s) {
        return s.replace("&#x3c;", "<").replace("&#x3C;", "<")
                .replace("&#60;", "<").replace("&lt;", "<")
                .replace("&#x27;", "'").replace("&#39;", "'")
                .replace("&quot;", "\"");
    }

    public static String detectar(String valor) {
        if (valor == null || valor.isEmpty()) return null;
        if (valor.indexOf('\0') >= 0 || valor.toLowerCase().contains("%00")) return "SQL_INJECTION";

        String d1 = urlDecodeSafe(valor);
        String d2 = unescapeBasicEntities(urlDecodeSafe(d1));
        for (String v : new String[] { valor, d1, d2 }) {
            if (v.indexOf('\0') >= 0) return "SQL_INJECTION";
            if (SQLI.matcher(v).find()) return "SQL_INJECTION";
            if (XSS.matcher(v).find()) return "XSS";
        }
        return null;
    }
}
