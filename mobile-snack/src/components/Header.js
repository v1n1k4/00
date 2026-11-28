import React from 'react';
import { View, Text, ScrollView, TouchableOpacity } from 'react-native';
import { C, st } from '../styles/styles';
import { PAGES, getHomePageForRole } from '../data/mockData';

export default function Header({ page, go, drawerOpen, setDrawerOpen, currentUser, allowedPages, onLogout }) {
  const tabsToRender = allowedPages && allowedPages.length > 0 ? allowedPages : PAGES;
  const homeTarget = currentUser ? getHomePageForRole(currentUser.perfil) : 'form_login';

  return (
    <View>
      <View style={st.header}>
        <TouchableOpacity onPress={() => setDrawerOpen(!drawerOpen)} style={st.menuBtn} accessibilityLabel="Abrir menu">
          <View style={st.bar} />
          <View style={st.bar} />
          <View style={st.bar} />
        </TouchableOpacity>

        <TouchableOpacity onPress={() => go(homeTarget)} style={st.brandRow}>
          <View style={st.xBadge}><Text style={st.xBadgeTxt}>X</Text></View>
          <Text style={st.brandTxt}>CLAEX</Text>
        </TouchableOpacity>

        <View style={st.headerRight}>
          {currentUser ? (
            <>
              <View style={[st.tagIce, { alignSelf: 'center', paddingVertical: 4 }]}>
                <Text style={st.tagIceTxt}>{currentUser.perfil}</Text>
              </View>
              <TouchableOpacity onPress={onLogout} style={[st.btnGhostSm, { borderColor: C.red }]}>
                <Text style={[st.btnGhostSmTxt, { color: C.red }]}>SAIR</Text>
              </TouchableOpacity>
            </>
          ) : (
            <>
              <TouchableOpacity onPress={() => go('form_login')} style={st.btnBlueSm}>
                <Text style={st.btnBlueSmTxt}>LOGIN / CADASTRO</Text>
              </TouchableOpacity>
            </>
          )}
        </View>
      </View>

      <View style={st.tabStripWrap}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={st.tabStrip}>
          {tabsToRender.map((p) => {
            const active = page === p.id;
            return (
              <TouchableOpacity key={p.id} onPress={() => go(p.id)} style={[st.tabPill, active && st.tabPillOn]}>
                <Text style={[st.tabPillTxt, active && st.tabPillTxtOn]}>{p.short}</Text>
              </TouchableOpacity>
            );
          })}
        </ScrollView>
      </View>

      {drawerOpen && (
        <View style={st.drawer}>
          <View style={st.drawerHead}>
            <Text style={st.drawerTitle}>
              {currentUser
                ? `ABAS DO PERFIL · ${currentUser.perfil} (${tabsToRender.length})`
                : 'PORTAL DE ACESSO CLAEX'}
            </Text>
            <TouchableOpacity onPress={() => setDrawerOpen(false)} style={st.btnGhostSm}>
              <Text style={st.btnGhostSmTxt}>✕</Text>
            </TouchableOpacity>
          </View>
          {currentUser && (
            <View style={{ padding: 8, backgroundColor: C.paper, borderWidth: 2, borderColor: C.ink, marginBottom: 8 }}>
              <Text style={[st.label, { color: C.blue }]}>{currentUser.nome}</Text>
              <Text style={st.monoMeta}>{currentUser.email} · Sessão automática ativa</Text>
            </View>
          )}
          {tabsToRender.map((p) => (
            <TouchableOpacity key={p.id} onPress={() => go(p.id)} style={[st.drawerItem, page === p.id && st.drawerItemOn]}>
              <Text style={[st.drawerItemTxt, page === p.id && { color: C.white }]}>{p.label}</Text>
            </TouchableOpacity>
          ))}
          {currentUser && (
            <TouchableOpacity onPress={onLogout} style={[st.btnGhost, { marginTop: 10, borderColor: C.red }]}>
              <Text style={[st.btnGhostTxt, { color: C.red }]}>ENCERRAR SESSÃO (SAIR)</Text>
            </TouchableOpacity>
          )}
        </View>
      )}
    </View>
  );
}
