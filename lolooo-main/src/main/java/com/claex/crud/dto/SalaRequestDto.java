package com.claex.crud.dto;

import java.time.LocalTime;

/**
 * DTO de entrada para criação/edição de Sala (impede Mass Assignment em SalaEntity / id_sala / escola).
 */
public record SalaRequestDto(
        String nome_sala,
        Integer duracao_aula,
        Integer duracao_intervalo,
        Integer quant_aula,
        String inicio_aula
) {
    public String validar() {
        if (nome_sala == null || nome_sala.isBlank() || nome_sala.trim().length() < 2 || nome_sala.trim().length() > 120) {
            return "Nome da sala inválido (2 a 120 caracteres).";
        }
        if (nome_sala.indexOf('<') >= 0 || nome_sala.indexOf('>') >= 0) {
            return "Nome da sala não pode conter tags HTML.";
        }
        int dur = duracao_aula != null ? duracao_aula : 50;
        int inter = duracao_intervalo != null ? duracao_intervalo : 20;
        int qtd = quant_aula != null ? quant_aula : 5;
        if (dur < 10 || dur > 240 || inter < 0 || inter > 120 || qtd < 1 || qtd > 12) {
            return "Parâmetros de duração ou quantidade de aulas fora dos limites permitidos.";
        }
        try {
            parseHorario();
        } catch (Exception e) {
            return "Horário inicial inválido.";
        }
        return null;
    }

    public LocalTime parseHorario() {
        String raw = (inicio_aula == null || inicio_aula.isBlank()) ? "07:30:00" : inicio_aula.trim();
        if (raw.length() == 5) raw += ":00";
        return LocalTime.parse(raw);
    }
}
