export const steps = [
  ['Professores', 'Cada professor informa quando pode dar aula. O motor respeita as janelas de disponibilidade e a carga semanal.'],
  ['Salas', 'Salas e laboratórios entram com capacidade e horários livres. Regra simples: uma sala, uma turma por horário.'],
  ['Turmas', 'Cada turma traz suas matérias e a quantidade de aulas por dia, sem buracos no meio da grade.'],
  ['Regras', 'As restrições viram regras: no máximo 2 aulas seguidas, janelas compactas e equilíbrio entre exatas e humanas.'],
  ['Otimizador', 'NSGA-II + Simulated Annealing testam milhares de combinações e ficam só com as melhores.'],
  ['Grade final', 'Resultado: uma grade sem conflitos, que administração, professores e alunos consultam em qualquer lugar.'],
];

export const days = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex'];
export const grid = [
  ['08h', ['Matemática', 'História', 'Inglês', 'Física', 'Química']],
  ['09h', ['Português', 'Matemática', 'Geografia', 'Matemática', 'Inglês']],
  ['10h', ['Biologia', 'Português', 'Matemática', 'História', 'Português']],
  ['11h', ['Geografia', 'Biologia', 'Português', 'Química', 'Física']],
];

export const profiles = {
  Administração: {
    title: 'Monte e ajuste a grade da escola inteira.',
    items: ['Cadastre salas, turmas e professores', 'Gere a grade automática sem conflitos', 'Acompanhe a ocupação das salas'],
    card: ['Ocupação das salas', [['Sala 101', 88], ['Sala 102', 72], ['Laboratório', 55]]],
  },
  Professores: {
    title: 'Suas aulas da semana, num relance.',
    items: ['Veja turmas, salas e horários', 'Informe sua disponibilidade', 'Receba avisos de mudanças'],
    card: ['Hoje · Prof. Marina', [['08:00', 'Matemática · 8º A · Sala 101'], ['10:00', 'Matemática · 9º B · Sala 204'], ['13:30', 'Planejamento']]],
  },
  Alunos: {
    title: 'Saiba sempre qual é a próxima aula.',
    items: ['Horário da sua turma, sempre atualizado', 'Sala e professor de cada aula', 'Funciona no celular'],
    card: ['Hoje · 8º A', [['08:00', 'Matemática · Sala 101'], ['09:00', 'História · Sala 101'], ['10:00', 'Inglês · Sala 103']]],
  },
};

export const team = [
  { name: 'Vini', img: 'vini.jpg', role: 'Back-End Java, Arquitetura & IA', lead: true,
    text: 'Back-end em Java + Spring Boot, persistência JPA/MySQL, APIs RESTful, integração com IA e o motor CLAEX.',
    tags: ['Java 17', 'Spring Boot', 'MySQL', 'IA'], url: 'https://br.linkedin.com/in/vinicius-castilho-39153b358' },
  { name: 'Daniel', img: 'daniel.jpg', role: 'Desenvolvedor Full-Stack',
    text: 'Desenvolvimento de interfaces, integração com APIs e apoio na modelagem dos fluxos escolares.',
    tags: ['Front-End', 'APIs REST', 'Full-Stack'], url: 'https://br.linkedin.com/in/daniel-da-silva-pereira-2ab525352' },
  { name: 'Samuel', img: 'samuel.jpg', role: 'Desenvolvedor Full-Stack',
    text: 'Fluxos de dados escolares ponta a ponta, regras de negócio e experiência do usuário.',
    tags: ['Spring Data', 'JavaScript', 'UX Flow'], url: 'https://br.linkedin.com/in/samuel-arthur-barbosa-50ba37359' },
];
