package com.claex.crud.security;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

import org.springframework.stereotype.Component;

/**
 * Rate limiter por IP/usuário para endpoints computacionalmente intensivos (NSGA-II, IA, recuperação de senha).
 */
@Component
public class EndpointRateLimiter {

    private static final int MAX_REQS_POR_MINUTO = 15;
    private static final long JANELA_MS = 60_000L;
    private final Map<String, Deque<Long>> hits = new ConcurrentHashMap<>();

    /** Retorna 0 se permitido, ou segundos para Retry-After se bloqueado. */
    public long verificar(String chave) {
        long agora = System.currentTimeMillis();
        long corte = agora - JANELA_MS;
        Deque<Long> fila = hits.computeIfAbsent(chave, k -> new ArrayDeque<>());
        synchronized (fila) {
            while (!fila.isEmpty() && fila.peekFirst() <= corte) {
                fila.pollFirst();
            }
            if (fila.size() >= MAX_REQS_POR_MINUTO) {
                long maisAntigo = fila.peekFirst();
                return Math.max(1L, (JANELA_MS - (agora - maisAntigo)) / 1000L);
            }
            fila.addLast(agora);
            return 0L;
        }
    }
}
