import { memo, useState } from 'react';
import { steps, days, grid, profiles, team } from './data.js';

const Nav = memo(() => (
  <header className="nav">
    <a href="#top" className="brand">CLAEX</a>
    <nav aria-label="Navegação principal">
      <a href="#como">Como funciona</a>
      <a href="#exemplo">Exemplo</a>
      <a href="#perfis">Perfis</a>
      <a href="#equipe">Equipe</a>
    </nav>
  </header>
));

function Hero() {
  return (
    <section className="hero" id="top">
      <span className="eyebrow">Grade escolar inteligente</span>
      <h1>Grades de horário <em>sem conflitos</em>, geradas em segundos.</h1>
      <p>O CLAEX cruza professores, salas e turmas e entrega a melhor grade possível para a sua escola.</p>
      <a href="#como" className="btn">Veja como funciona ↓</a>
    </section>
  );
}

function Steps() {
  const [i, setI] = useState(0);
  return (
    <section id="como" className="section">
      <h2>Como funciona</h2>
      <div className="steps" role="tablist">
        {steps.map(([n], k) => (
          <button key={n} role="tab" aria-selected={k === i} className={k === i ? 'on' : ''} onClick={() => setI(k)}>
            {k + 1}. {n}
          </button>
        ))}
      </div>
      <div className="panel"><h3>{steps[i][0]}</h3><p>{steps[i][1]}</p></div>
    </section>
  );
}

function Example() {
  return (
    <section id="exemplo" className="section">
      <h2>Exemplo de grade</h2>
      <p className="muted">Turma 8º A — gerada automaticamente.</p>
      <div className="table-wrap">
        <table>
          <thead><tr><th></th>{days.map((d) => <th key={d}>{d}</th>)}</tr></thead>
          <tbody>
            {grid.map(([h, row]) => (
              <tr key={h}><th>{h}</th>{row.map((m, k) => <td key={k}>{m}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Profiles() {
  const names = Object.keys(profiles);
  const [p, setP] = useState(names[0]);
  const { title, items, card } = profiles[p];
  return (
    <section id="perfis" className="section">
      <h2>Cada perfil enxerga o que importa.</h2>
      <div className="steps" role="tablist">
        {names.map((n) => (
          <button key={n} role="tab" aria-selected={n === p} className={n === p ? 'on' : ''} onClick={() => setP(n)}>{n}</button>
        ))}
      </div>
      <div className="panel two">
        <div>
          <h3>{title}</h3>
          <ul>{items.map((t) => <li key={t}>{t}</li>)}</ul>
        </div>
        <div className="card">
          <small>{card[0]}</small>
          {card[1].map(([a, b]) => (
            <div className="row" key={a}>
              <span>{a}</span>
              {typeof b === 'number'
                ? <><div className="bar"><i style={{ width: `${b}%` }} /></div><b>{b}%</b></>
                : <span>{b}</span>}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function Team() {
  return (
    <section id="equipe" className="section">
      <h2>Quem construiu.</h2>
      <div className="team">
        {team.map((m) => (
          <article key={m.name} className={m.lead ? 'member lead' : 'member'}>
            <img src={m.img} width="96" height="96" alt={`Foto de ${m.name}`} loading="lazy" decoding="async" />
            <h3>{m.name}</h3>
            <div className="role">{m.role}</div>
            <p>{m.text}</p>
            <div className="tags">{m.tags.map((t) => <span key={t}>{t}</span>)}</div>
            <a href={m.url} target="_blank" rel="noopener noreferrer">LinkedIn ↗</a>
          </article>
        ))}
      </div>
    </section>
  );
}

export default function App() {
  return (
    <>
      <Nav />
      <main>
        <Hero />
        <Steps />
        <Example />
        <Profiles />
        <Team />
      </main>
      <footer>© {new Date().getFullYear()} CLAEX</footer>
    </>
  );
}
