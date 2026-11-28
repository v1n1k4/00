import React, { useState } from 'react';
import { View, Text, TouchableOpacity, TextInput } from 'react-native';
import { C, st } from '../styles/styles';

export default function LoginScreen({ go, notify, onLogin, users = [], setUsers }) {
  const [mode, setMode] = useState('login'); // 'login' | 'cadastro'
  const [user, setUser] = useState('');
  const [pass, setPass] = useState('');
  const [remember, setRemember] = useState(true);

  // Campos de Cadastro na mesma tela
  const [nome, setNome] = useState('');
  const [email, setEmail] = useState('');
  const [senhaCad, setSenhaCad] = useState('');
  const [perfil, setPerfil] = useState('ALUNO');

  const entrar = () => {
    if (!user.trim() || !pass.trim()) {
      return notify('Campos obrigatórios', 'Preencha seu usuário/e-mail e senha.', 'err');
    }
    const q = user.trim().toLowerCase();
    const found = users.find(
      (u) => u.nome.toLowerCase().includes(q) || u.email.toLowerCase() === q
    );
    const loggedUser = found || {
      id: Date.now(),
      nome: user.trim(),
      email: q.includes('@') ? q : `${q}@claex.com`,
      perfil: q.includes('adm') ? 'ADMIN' : q.includes('prof') ? 'PROFESSOR' : 'ALUNO',
    };
    if (onLogin) onLogin(loggedUser, remember);
  };

  const quickLogin = (role) => {
    const map = {
      ADMIN: { id: 101, nome: 'Administrador CLAEX', email: 'admin@claex.com', perfil: 'ADMIN' },
      PROFESSOR: { id: 102, nome: 'Prof. Carlos Mendes', email: 'carlos@claex.com', perfil: 'PROFESSOR' },
      ALUNO: { id: 103, nome: 'Lucas Andrade (3º EM A)', email: 'lucas@aluno.claex.com', perfil: 'ALUNO' },
    };
    if (onLogin) onLogin(map[role], remember);
  };

  const concluirCadastro = () => {
    if (!nome.trim() || !email.trim() || !senhaCad.trim()) {
      return notify('Campos obrigatórios', 'Preencha nome, e-mail e senha.', 'err');
    }
    if (senhaCad.length < 4) {
      return notify('Senha curta', 'A senha deve ter pelo menos 4 caracteres.', 'err');
    }
    const novo = {
      id: Date.now(),
      nome: nome.trim(),
      email: email.trim().toLowerCase(),
      perfil,
    };
    if (setUsers) setUsers([...users, novo]);
    if (onLogin) onLogin(novo, remember);
  };

  return (
    <View style={st.section}>
      {/* Banner Institucional CLAEX */}
      <View style={[st.card, { backgroundColor: C.ink }]}>
        <View style={st.tagIce}><Text style={st.tagIceTxt}>[PORTAL UNIFICADO // RBAC]</Text></View>
        <Text style={[st.h2, { color: C.white, marginTop: 8, borderBottomColor: C.iceBright }]}>
          BEM-VINDO AO <Text style={{ color: C.iceBright }}>CLAEX</Text>
        </Text>
        <Text style={[st.p, { color: C.slate }]}>
          Ao entrar, o aplicativo salva sua sessão automaticamente e libera apenas as abas correspondentes ao seu perfil:
        </Text>
        <Text style={[st.bullet, { color: C.white }]}>• ADMIN: Vê todas as abas (Salas, Grade, + Sala, Config, Prof, Cadastros)</Text>
        <Text style={[st.bullet, { color: C.white }]}>• PROFESSOR: Área do Professor (Disponibilidade/Matérias) + Salas & Grades</Text>
        <Text style={[st.bullet, { color: C.white }]}>• ALUNO: Salas & Grade Horária da Turma</Text>

        <Text style={[st.label, { color: C.iceBright, marginTop: 12 }]}>ACESSO RÁPIDO (1 TOQUE):</Text>
        <View style={{ flexDirection: 'row', gap: 6, marginTop: 6 }}>
          {['ADMIN', 'PROFESSOR', 'ALUNO'].map((r) => (
            <TouchableOpacity key={r} onPress={() => quickLogin(r)} style={[st.btnBlueSm, { flex: 1, alignItems: 'center', borderColor: C.white }]}>
              <Text style={st.btnBlueSmTxt}>⚡ {r}</Text>
            </TouchableOpacity>
          ))}
        </View>
      </View>

      {/* Seletor Login / Cadastro na mesma página */}
      <View style={[st.card, { marginTop: 14 }]}>
        <View style={st.roleTabs}>
          <TouchableOpacity onPress={() => setMode('login')} style={[st.roleTab, mode === 'login' && st.roleTabOn]}>
            <Text style={[st.roleTabTxt, mode === 'login' && { color: C.white }]}>01 // ENTRAR (LOGIN)</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setMode('cadastro')} style={[st.roleTab, mode === 'cadastro' && st.roleTabOn, { borderRightWidth: 0 }]}>
            <Text style={[st.roleTabTxt, mode === 'cadastro' && { color: C.white }]}>02 // CRIAR CONTA</Text>
          </TouchableOpacity>
        </View>

        {mode === 'login' ? (
          <View>
            <View style={st.tagIce}><Text style={st.tagIceTxt}>AUTENTICAÇÃO SEGURA</Text></View>
            <Text style={[st.h3, { marginTop: 8 }]}>ENTRAR NO SISTEMA</Text>

            <Text style={[st.label, { marginTop: 12 }]}>NOME DE USUÁRIO OU E-MAIL</Text>
            <TextInput
              value={user}
              onChangeText={setUser}
              placeholder="Ex: admin@claex.com ou carlos@claex.com"
              placeholderTextColor={C.muted}
              autoCapitalize="none"
              style={st.input}
            />

            <Text style={[st.label, { marginTop: 12 }]}>SENHA DE ACESSO</Text>
            <TextInput
              value={pass}
              onChangeText={setPass}
              secureTextEntry
              placeholder="Sua senha de acesso"
              placeholderTextColor={C.muted}
              style={st.input}
            />

            <TouchableOpacity
              onPress={() => setRemember(!remember)}
              style={{ flexDirection: 'row', alignItems: 'center', marginTop: 12, padding: 10, backgroundColor: C.paper, borderWidth: 2, borderColor: C.ink }}>
              <View style={{ width: 20, height: 20, borderWidth: 2, borderColor: C.ink, backgroundColor: remember ? C.blue : C.white, alignItems: 'center', justifyContent: 'center', marginRight: 10 }}>
                {remember && <Text style={{ color: C.white, fontWeight: '900', fontSize: 12 }}>✓</Text>}
              </View>
              <Text style={[st.label, { flex: 1 }]}>MANTER CONECTADO AUTOMATICAMENTE</Text>
            </TouchableOpacity>

            <TouchableOpacity onPress={entrar} style={[st.btnBlue, { marginTop: 14 }]}>
              <Text style={st.btnBlueTxt}>ENTRAR NO SISTEMA →</Text>
            </TouchableOpacity>

            <TouchableOpacity onPress={() => setMode('cadastro')} style={{ marginTop: 12, alignItems: 'center' }}>
              <Text style={st.p}>Não possui uma conta? <Text style={st.linkBlue}>Criar nova conta aqui</Text></Text>
            </TouchableOpacity>
          </View>
        ) : (
          <View>
            <View style={st.tagIce}><Text style={st.tagIceTxt}>NOVO REGISTRO // MULTIPERFIL</Text></View>
            <Text style={[st.h3, { marginTop: 8 }]}>CRIAR NOVA CONTA</Text>

            <Text style={[st.label, { marginTop: 12 }]}>NOME COMPLETO / INSTITUIÇÃO</Text>
            <TextInput
              value={nome}
              onChangeText={setNome}
              placeholder="Ex: Prof. Carlos ou Escola Estadual"
              placeholderTextColor={C.muted}
              style={st.input}
            />

            <Text style={[st.label, { marginTop: 12 }]}>E-MAIL INSTITUCIONAL</Text>
            <TextInput
              value={email}
              onChangeText={setEmail}
              keyboardType="email-address"
              autoCapitalize="none"
              placeholder="seuemail@escola.com"
              placeholderTextColor={C.muted}
              style={st.input}
            />

            <Text style={[st.label, { marginTop: 12 }]}>SENHA DE ACESSO</Text>
            <TextInput
              value={senhaCad}
              onChangeText={setSenhaCad}
              secureTextEntry
              placeholder="Mínimo de 4 caracteres"
              placeholderTextColor={C.muted}
              style={st.input}
            />

            <Text style={[st.label, { marginTop: 12 }]}>ESCOLHA O PERFIL (DEFINE AS ABAS):</Text>
            <View style={st.tagsRow}>
              {[
                ['ALUNO', 'Salas & Grade'],
                ['PROFESSOR', 'Docente & Grade'],
                ['ADMIN', 'Vê Tudo'],
              ].map(([p, desc]) => (
                <TouchableOpacity
                  key={p}
                  onPress={() => setPerfil(p)}
                  style={[st.tagIce, { paddingVertical: 6, paddingHorizontal: 10 }, perfil === p && { backgroundColor: C.blue }]}>
                  <Text style={[st.tagIceTxt, perfil === p && { color: C.white }]}>{p} ({desc})</Text>
                </TouchableOpacity>
              ))}
            </View>

            <TouchableOpacity onPress={concluirCadastro} style={[st.btnBlue, { marginTop: 16 }]}>
              <Text style={st.btnBlueTxt}>CONCLUIR CADASTRO & ENTRAR →</Text>
            </TouchableOpacity>

            <TouchableOpacity onPress={() => setMode('login')} style={{ marginTop: 12, alignItems: 'center' }}>
              <Text style={st.p}>Já possui uma conta? <Text style={st.linkBlue}>Fazer login</Text></Text>
            </TouchableOpacity>
          </View>
        )}
      </View>
    </View>
  );
}
