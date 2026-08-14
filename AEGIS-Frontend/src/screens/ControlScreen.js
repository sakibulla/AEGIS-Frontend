import React, { useState } from 'react';
import {
  View, Text, StyleSheet, TouchableOpacity, ScrollView,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { Typography, Radius, getResponsiveTypography, getResponsiveSpacing } from '../constants/theme';
import { useTheme } from '../context/ThemeContext';
import { StatusPip } from '../components/SwarmUI';
import { useTelemetry } from '../hooks/useTelemetry';
import { useResponsive } from '../utils/responsive';

export default function ControlScreen() {
  const { colors } = useTheme();
  const responsive = useResponsive();
  const {
    bots,
    connected,
    error,
    scenarioIndex,
    scenarioCount,
    scenarioName,
    cycleScenario,
  } = useTelemetry();

  const triggerManualEmergency = async () => {
    try {
      await fetch('http://localhost:8000/api/v1/emergency/manual-call', { method: 'POST' });
      if (typeof alert === 'function') {
        alert('Manual emergency contact sent to emergency services');
      }
    } catch (err) {
      console.warn('[AEGIS] Manual emergency call failed', err);
    }
  };
  const [selectedBot, setSelectedBot] = useState(bots[0]?.id || 'pathfinder');

  const styles = getStyles(colors, responsive);
  const bot = bots.find((b) => b.id === selectedBot) || bots[0] || { id: 'pathfinder', status: 'offline', battery: 0, role: 'Unknown' };

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <View>
          <Text style={styles.headerTitle}>Bot Status</Text>
          <Text style={styles.headerSubtitle}>Telemetry and connection snapshot</Text>
        </View>
        <View style={[
          styles.statusBannerTop,
          { backgroundColor: connected ? colors.greenDim : colors.amberDim },
        ]}
        >
          <Ionicons name="pulse" size={14} color={connected ? colors.green : colors.amber} />
          <Text style={[styles.statusPillText, { color: connected ? colors.green : colors.amber }]}>{connected ? 'Live telemetry' : 'Connecting...'}</Text>
        </View>
      </View>
      {error ? <Text style={styles.statusError}>Telemetry error: {error}</Text> : null}
      <View style={styles.testBanner}>
        <View>
          <Text style={styles.testTitle}>Active Scenario: {scenarioIndex}/{scenarioCount}</Text>
          <Text style={styles.testSubtitle}>{scenarioName}</Text>
        </View>
        <TouchableOpacity style={styles.testButton} onPress={cycleScenario} activeOpacity={0.8}>
          <Text style={styles.testButtonText}>Cycle Next Test Scenario</Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.scroll} contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        <View style={styles.section}>
          <Text style={styles.sectionLabel}>SELECT BOT</Text>
          <View style={styles.botSelectorRow}>
            {bots.map((b) => (
              <TouchableOpacity
                key={b.id}
                style={[styles.botSel, selectedBot === b.id && { borderColor: b.color, backgroundColor: b.color + '18' }]}
                onPress={() => setSelectedBot(b.id)}
              >
                <View style={[styles.botSelDot, { backgroundColor: b.color }]} />
                <Text style={[styles.botSelName, selectedBot === b.id && { color: b.color }]}>{b.name}</Text>
                <StatusPip status={b.status} />
              </TouchableOpacity>
            ))}
          </View>
        </View>

        <View style={styles.section}>
          <Text style={styles.sectionLabel}>LIVE TELEMETRY</Text>
          <View style={styles.telemetryCard}>
            <TelRow label="Battery" value={`${bot.battery}%`} color={bot.battery > 30 ? colors.green : colors.red} colors={colors} responsive={responsive} />
            <TelRow label="Status" value={bot.status.toUpperCase()} color={bot.status === 'online' ? colors.green : colors.amber} colors={colors} responsive={responsive} />
            <TelRow label="Role" value={bot.role} colors={colors} responsive={responsive} />
            <TelRow label="Comm link" value="ESP-NOW + Wi-Fi" color={colors.cyan} colors={colors} responsive={responsive} />
            <TelRow label="Firmware" value="v1.0.0 (ESP-IDF)" colors={colors} responsive={responsive} />
          </View>
        </View>

        {bot.mapPacket && (
          <View style={styles.section}>
            <Text style={styles.sectionLabel}>Pathfinder sweep</Text>
            <DistanceSweep distances={bot.mapPacket.ultrasonic_distances_cm || []} colors={colors} responsive={responsive} />
            <View style={styles.mapSummary}>
              <Text style={styles.mapSummaryText}>Snap {bot.mapPacket.snap_index}/{bot.mapPacket.total_snaps}</Text>
              <Text style={styles.mapSummaryText}>{bot.mapPacket.has_door ? 'Door detected' : 'No door'}</Text>
            </View>
          </View>
        )}

        {(bot.hazardData || bot.wakeWordTriggered || bot.firstAidDelivered) && (
          <View style={styles.section}>
            <Text style={styles.sectionLabel}>Bot details</Text>
            {bot.hazardData ? (
              <View style={styles.hazardCard}>
                <Text style={styles.hazardLabel}>Hazard data</Text>
                <HazardRow label="Gas PPM" value={`${bot.hazardData.gas_ppm}`} colors={colors} styles={styles} />
                <HazardRow label="Gas alert" value={bot.hazardData.gas_alert ? 'Yes' : 'No'} colors={colors} styles={styles} />
                <HazardRow label="Fire" value={bot.hazardData.fire_detected ? 'Yes' : 'No'} colors={colors} styles={styles} />
                <HazardRow label="Temp" value={`${bot.hazardData.temperature_c}°C`} colors={colors} styles={styles} />
              </View>
            ) : null}
            {bot.wakeWordTriggered ? (
              <View style={styles.detailCard}>
                <Text style={styles.detailLabel}>Wake Word</Text>
                <Text style={styles.detailValue}>{bot.wakeWordLabel || 'Unknown'}</Text>
              </View>
            ) : null}
            {bot.firstAidDelivered ? (
              <View style={styles.detailCard}>
                <Text style={styles.detailLabel}>First Aid</Text>
                <Text style={styles.detailValue}>Delivered</Text>
              </View>
            ) : null}
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function TelRow({ label, value, color, colors, responsive }) {
  const styles = getStyles(colors, responsive);

  return (
    <View style={styles.telRow}>
      <Text style={styles.telLabel}>{label}</Text>
      <Text style={[styles.telValue, { color: color || colors.textPrimary }]}>{value}</Text>
    </View>
  );
}

const getStyles = (colors, responsive) => {
  const typo = getResponsiveTypography(responsive.deviceType);
  const space = getResponsiveSpacing(responsive.deviceType);

  return StyleSheet.create({
    safe: { flex: 1, backgroundColor: colors.bg0 },
    scroll: { flex: 1 },
    content: {
      paddingBottom: space.xxl * 2,
      maxWidth: responsive.isDesktop ? 1200 : '100%',
      alignSelf: 'center',
      width: '100%',
    },
    header: {
      flexDirection: responsive.isSmallDevice ? 'column' : 'row',
      justifyContent: 'space-between',
      alignItems: responsive.isSmallDevice ? 'flex-start' : 'center',
      paddingHorizontal: space.lg,
      paddingVertical: space.md,
      borderBottomWidth: 0.5,
      borderBottomColor: colors.border,
      gap: responsive.isSmallDevice ? space.sm : 0,
    },
    headerTitle: { fontSize: typo.lg, fontWeight: Typography.bold, color: colors.textPrimary },
    headerSubtitle: { fontSize: typo.xs, color: colors.textMuted, marginTop: 2 },
    statusBannerTop: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 6,
      paddingHorizontal: responsive.isDesktop ? space.md : 10,
      paddingVertical: responsive.isDesktop ? 6 : 4,
      borderRadius: Radius.full,
    },
    statusPillText: { fontSize: typo.xs, fontWeight: Typography.bold, letterSpacing: 0.5 },
    statusError: {
      marginTop: space.sm,
      paddingHorizontal: space.lg,
      color: colors.red,
      fontSize: typo.xs,
    },
    section: { paddingHorizontal: space.lg, paddingTop: space.xl },
    sectionLabel: { fontSize: typo.xs, fontWeight: Typography.bold, color: colors.textMuted, letterSpacing: 0.8, textTransform: 'uppercase', marginBottom: space.sm },
    botSelectorRow: { gap: space.sm },
    botSel: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: space.sm,
      paddingVertical: responsive.isDesktop ? space.md : 10,
      paddingHorizontal: space.md,
      backgroundColor: colors.bg1,
      borderWidth: 0.5,
      borderColor: colors.border,
      borderRadius: Radius.md,
    },
    botSelDot: { width: 8, height: 8, borderRadius: Radius.full },
    botSelName: { flex: 1, fontSize: typo.sm, fontWeight: Typography.medium, color: colors.textSecondary },
    telemetryCard: {
      backgroundColor: colors.bg1,
      borderWidth: 0.5,
      borderColor: colors.border,
      borderRadius: Radius.lg,
      overflow: 'hidden',
    },
    telRow: {
      flexDirection: 'row',
      justifyContent: 'space-between',
      alignItems: 'center',
      paddingHorizontal: space.md,
      paddingVertical: responsive.isDesktop ? space.md : 11,
      borderBottomWidth: 0.5,
      borderBottomColor: colors.border,
    },
    telLabel: { fontSize: typo.sm, color: colors.textSecondary },
    telValue: { fontSize: typo.sm, fontWeight: Typography.medium },
    testBanner: {
      marginHorizontal: space.lg,
      marginTop: space.md,
      padding: space.md,
      borderRadius: Radius.lg,
      backgroundColor: colors.bg1,
      borderWidth: 0.5,
      borderColor: colors.border,
      flexDirection: 'row',
      justifyContent: 'space-between',
      alignItems: 'center',
      gap: space.sm,
    },
    testTitle: { fontSize: typo.sm, fontWeight: Typography.bold, color: colors.textPrimary },
    testSubtitle: { fontSize: typo.xs, color: colors.textMuted, marginTop: 2 },
    testButton: {
      paddingVertical: space.sm,
      paddingHorizontal: space.md,
      backgroundColor: colors.cyan,
      borderRadius: Radius.full,
    },
    testButtonText: { fontSize: typo.xs, fontWeight: Typography.bold, color: colors.bg0 },
    mapSummary: {
      marginTop: space.sm,
      flexDirection: 'row',
      justifyContent: 'space-between',
      gap: space.sm,
    },
    mapSummaryText: { fontSize: typo.xs, color: colors.textSecondary },
    sweepContainer: {
      width: '100%',
      minHeight: 120,
      borderRadius: Radius.lg,
      backgroundColor: colors.bg1,
      borderWidth: 0.5,
      borderColor: colors.border,
      padding: space.sm,
    },
    sweepRow: {
      flexDirection: 'row',
      gap: 4,
      alignItems: 'flex-end',
      justifyContent: 'space-between',
      paddingTop: space.sm,
    },
    sweepBar: {
      width: 8,
      borderRadius: Radius.md,
      backgroundColor: colors.cyan,
    },
    hazardCard: {
      marginTop: space.sm,
      backgroundColor: colors.bg1,
      borderRadius: Radius.lg,
      borderWidth: 0.5,
      borderColor: colors.border,
      padding: space.md,
    },
    hazardLabel: { fontSize: typo.sm, fontWeight: Typography.bold, color: colors.textPrimary, marginBottom: space.sm },
    hazardRow: {
      flexDirection: 'row',
      justifyContent: 'space-between',
      paddingVertical: 6,
      borderBottomWidth: 0.5,
      borderBottomColor: colors.border,
    },
    hazardLabelText: { fontSize: typo.xs, color: colors.textSecondary },
    hazardValueText: { fontSize: typo.sm, color: colors.textPrimary, fontWeight: Typography.medium },
    detailCard: {
      marginTop: space.sm,
      padding: space.md,
      borderRadius: Radius.lg,
      backgroundColor: colors.bg1,
      borderWidth: 0.5,
      borderColor: colors.border,
    },
    detailLabel: { fontSize: typo.xs, color: colors.textSecondary, marginBottom: 4 },
    detailValue: { fontSize: typo.sm, color: colors.textPrimary, fontWeight: Typography.medium },
  });
};

function DistanceSweep({ distances, colors, responsive }) {
  const styles = getSweepStyles(colors, responsive);
  const maxDistance = Math.max(...distances, 1);

  return (
    <View style={styles.sweepContainer}>
      <View style={styles.sweepRow}>
        {distances.map((distance, index) => {
          const height = Math.max(20, Math.min(100, Math.round((distance / maxDistance) * 100)));
          return <View key={index} style={[styles.sweepBar, { height }]} />;
        })}
      </View>
    </View>
  );
}

function HazardRow({ label, value, colors, styles }) {
  return (
    <View style={[styles.hazardRow, { justifyContent: 'space-between' }]}> 
      <Text style={styles.hazardLabelText}>{label}</Text>
      <Text style={styles.hazardValueText}>{value}</Text>
    </View>
  );
}

const getSweepStyles = (colors, responsive) => {
  const space = getResponsiveSpacing(responsive.deviceType);
  const Radius = {
    md: 8,
  };

  return StyleSheet.create({
    sweepContainer: {
      width: '100%',
      minHeight: 120,
      borderRadius: Radius.md,
      backgroundColor: colors.bg1,
      borderWidth: 0.5,
      borderColor: colors.border,
      padding: space.sm,
    },
    sweepRow: {
      flexDirection: 'row',
      gap: 4,
      alignItems: 'flex-end',
      justifyContent: 'space-between',
      paddingTop: space.sm,
    },
    sweepBar: {
      width: 8,
      borderRadius: 4,
      backgroundColor: colors.cyan,
    },
  });
};

