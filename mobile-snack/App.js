import React, { useState, useEffect, useRef } from 'react';
import { SafeAreaView, ScrollView, StatusBar, View, Text, Animated, Easing } from 'react-native';

import { C, st } from './src/styles/styles';
import { INITIAL_ROOMS, INITIAL_USERS, getPagesForRole, getHomePageForRole } from './src/data/mockData';

import Header from './src/components/Header';
import Footer from './src/components/Footer';
import Toast from './src/components/Toast';

import LandingScreen from './src/screens/LandingScreen';
import ListarSalaScreen from './src/screens/ListarSalaScreen';
import GradeScreen from './src/screens/GradeScreen';
import ProfessorScreen from './src/screens/ProfessorScreen';
import CadastrosScreen from './src/screens/CadastrosScreen';
import NovaSalaScreen from './src/screens/NovaSalaScreen';
import ConfigSalaScreen from './src/screens/ConfigSalaScreen';
import LoginScreen from './src/screens/LoginScreen';
import CadastroScreen from './src/screens/CadastroScreen';

/* ==========================================================================
   CLAEX MOBILE — EXPO SNACK & NATIVO
   1. Abre com a animação da logo CLAEX (Splash Screen)
   2. Abre a página unificada de Login / Cadastro (ou entra automático se já logado)
   3. Mantém a sessão salva automaticamente mesmo após fechar o app
   4. Exibe apenas as abas relacionadas ao perfil logado (ADMIN vê tudo,
      PROFESSOR vê Área do Professor + Salas + Grade, ALUNO vê Salas + Grade)
   ========================================================================== */

const STORAGE_KEY = 'claex_mobile_session_v10';

function loadSavedSession() {
  try {
    if (typeof localStorage !== 'undefined') {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) return JSON.parse(raw);
    }
  } catch (e) {}
  return null;
}

function saveSession(session, remember = true) {
  try {
    if (typeof localStorage !== 'undefined') {
      if (session && remember) localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
      else localStorage.removeItem(STORAGE_KEY);
    }
  } catch (e) {}
}

export default function App() {
  const [showSplash, setShowSplash] = useState(true);
  const [currentUser, setCurrentUser] = useState(null);
  const [users, setUsers] = useState(INITIAL_USERS);
  const [page, setPage] = useState('form_login');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [rooms, setRooms] = useState(INITIAL_ROOMS);
  const [selectedRoomId, setSelectedRoomId] = useState(1);
  const [toast, setToast] = useState(null);

  const claeW = useRef(new Animated.Value(0)).current;
  const xScale = useRef(new Animated.Value(0.4)).current;
  const subOp = useRef(new Animated.Value(0)).current;

  const notify = (title, msg, type = 'info') => {
    setToast({ title, msg, type });
    setTimeout(() => setToast(null), 3200);
  };

  useEffect(() => {
    // 1. Animação de abertura com a logo do CLAEX
    Animated.sequence([
      Animated.spring(xScale, { toValue: 1, friction: 6, useNativeDriver: false }),
      Animated.timing(claeW, { toValue: 196, duration: 850, easing: Easing.out(Easing.cubic), useNativeDriver: false }),
      Animated.timing(subOp, { toValue: 1, duration: 300, useNativeDriver: false }),
    ]).start();

    // 2. Verifica se já existe login automático salvo
    const timer = setTimeout(() => {
      const saved = loadSavedSession();
      if (saved && saved.perfil) {
        setCurrentUser(saved);
        setPage(getHomePageForRole(saved.perfil));
      } else {
        setPage('form_login');
      }
      setShowSplash(false);
    }, 2050);

    return () => clearTimeout(timer);
  }, []);

  const allowedPages = getPagesForRole(currentUser ? currentUser.perfil : null);

  const go = (id, roomId) => {
    if (roomId) setSelectedRoomId(roomId);
    const isAllowed = allowedPages.some((p) => p.id === id);
    if (!isAllowed && currentUser) {
      notify('Acesso por Perfil', `Seu perfil (${currentUser.perfil}) acessa apenas suas abas habilitadas.`, 'err');
      setPage(getHomePageForRole(currentUser.perfil));
      setDrawerOpen(false);
      return;
    }
    setPage(id);
    setDrawerOpen(false);
  };

  const handleLogin = (userObj, remember = true) => {
    setCurrentUser(userObj);
    saveSession(userObj, remember);
    const targetPage = getHomePageForRole(userObj.perfil);
    setPage(targetPage);
    notify('Sessão Iniciada', `Bem-vindo, ${userObj.nome} [${userObj.perfil}]`, 'ok');
  };

  const handleLogout = () => {
    setCurrentUser(null);
    saveSession(null, false);
    setPage('form_login');
    setDrawerOpen(false);
    notify('Sessão Encerrada', 'Você saiu da sua conta.', 'info');
  };

  if (showSplash) {
    return (
      <SafeAreaView style={[st.safe, { backgroundColor: C.ink, justifyContent: 'center', alignItems: 'center', padding: 20 }]}>
        <StatusBar barStyle="light-content" backgroundColor={C.ink} />
        <Text style={[st.cornerTxt, { marginBottom: 24 }]}>[CLAEX // INICIALIZANDO SISTEMA]</Text>
        <View style={st.lockupRow}>
          <Animated.View style={{ width: claeW, overflow: 'hidden', height: 68, justifyContent: 'center' }}>
            <Text style={st.claeWord} numberOfLines={1}>CLAE</Text>
          </Animated.View>
          <Animated.View style={[st.xAmpulheta, { transform: [{ scale: xScale }] }]}>
            <View style={st.xHalfL} />
            <View style={st.xHalfR} />
          </Animated.View>
        </View>
        <Animated.View style={{ opacity: subOp, alignItems: 'center', marginTop: 12 }}>
          <View style={st.introSubBox}>
            <Text style={st.introSubTxt}>MOTOR INTELIGENTE DE GRADES ESCOLARES</Text>
          </View>
          <Text style={[st.cornerTxt, { marginTop: 16, color: C.iceBright }]}>
            CARREGANDO PORTAL DE LOGIN & PERFIS...
          </Text>
        </Animated.View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={st.safe}>
      <StatusBar barStyle="dark-content" backgroundColor={C.white} />

      <Header
        page={page}
        go={go}
        drawerOpen={drawerOpen}
        setDrawerOpen={setDrawerOpen}
        currentUser={currentUser}
        allowedPages={allowedPages}
        onLogout={handleLogout}
      />

      <ScrollView style={st.body} contentContainerStyle={{ paddingBottom: 40 }}>
        {page === 'index' && <LandingScreen go={go} />}
        {page === 'listar_sala' && <ListarSalaScreen rooms={rooms} go={go} currentUser={currentUser} />}
        {page === 'grade' && <GradeScreen room={rooms.find(r => r.id === selectedRoomId) || rooms[0]} notify={notify} go={go} currentUser={currentUser} />}
        {page === 'painel_professor' && <ProfessorScreen notify={notify} currentUser={currentUser} />}
        {page === 'tabela_cadastros' && <CadastrosScreen notify={notify} users={users} setUsers={setUsers} />}
        {page === 'form_nova_sala' && <NovaSalaScreen rooms={rooms} setRooms={setRooms} go={go} notify={notify} />}
        {page === 'config_sala' && <ConfigSalaScreen room={rooms[0]} notify={notify} go={go} />}
        {page === 'form_login' && <LoginScreen go={go} notify={notify} onLogin={handleLogin} users={users} setUsers={setUsers} />}
        {page === 'form_cadastro' && <CadastroScreen go={go} notify={notify} onLogin={handleLogin} users={users} setUsers={setUsers} />}

        <Footer go={go} />
      </ScrollView>

      <Toast toast={toast} />
    </SafeAreaView>
  );
}
