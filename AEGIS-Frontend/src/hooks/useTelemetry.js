import { useEffect, useRef, useState } from 'react';
import {
  BOTS as initialBots,
  ALERTS as initialAlerts,
  INCIDENTS as initialIncidents,
} from '../constants/mockData';

const TELEMETRY_WS_URL = 'ws://localhost:8000/api/v1/ws/telemetry';
const RECONNECT_MS = 3000;

const BOT_META = {
  pathfinder: {
    id: 'pathfinder',
    name: 'Pathfinder',
    role: 'Explorer · SLAM',
    color: '#3dd68c',
    icon: 'map-search',
    location: { x: 0.18, y: 0.50 },
  },
  guardian: {
    id: 'guardian',
    name: 'Guardian',
    role: 'Rescue · Defence',
    color: '#3dd8ff',
    icon: 'shield-check',
    location: { x: 0.50, y: 0.44 },
  },
  warden: {
    id: 'warden',
    name: 'Warden',
    role: 'Hazard · Fire',
    color: '#f5a524',
    icon: 'flame',
    location: { x: 0.73, y: 0.50 },
  },
};

const STATUS_MAP = {
  PATROL: 'online',
  MAPPING: 'online',
  RESCUE: 'alert',
  ALERT: 'alert',
  OFFLINE: 'offline',
};

const SEVERITY_MAP = {
  HIGH: 'warning',
  MEDIUM: 'info',
  LOW: 'info',
};

const ICON_MAP = {
  GAS_LEAK: 'alert-triangle',
  FIRE: 'flame',
  MEDICAL_HELP: 'medical-kit',
  INTRUDER: 'eye',
  OBSTACLE: 'construct',
};

const formatTime = (timestamp) => {
  if (!timestamp) {
    return 'now';
  }
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) {
    return timestamp;
  }
  const diffSeconds = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSeconds < 60) {
    return 'Just now';
  }
  if (diffSeconds < 3600) {
    return `${Math.floor(diffSeconds / 60)}m ago`;
  }
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
};

function mapBackendBot(bot) {
  const botId = (bot.bot_id || '').toLowerCase();
  const meta = BOT_META[botId] || {
    id: botId,
    name: bot.bot_id || 'Unknown',
    role: 'Unknown',
    color: '#888',
    icon: 'hardware-chip',
    location: { x: 0.5, y: 0.5 },
  };

  const mapPacket = bot.map_packet || bot.mapPacket || null;
  const visionDetections = bot.vision_detections || bot.visionDetections || [];
  const hazardData = bot.hazard_data || bot.hazardData || null;

  return {
    id: meta.id,
    name: meta.name,
    role: meta.role,
    status: STATUS_MAP[bot.status] || 'offline',
    battery: bot.battery_pct ?? 0,
    freeHeap: bot.free_heap ?? 0,
    psram: bot.psram ?? 0,
    timestamp: bot.timestamp || '',
    mapCoverage: mapPacket && typeof mapPacket.snap_index === 'number' && typeof mapPacket.total_snaps === 'number'
      ? Math.round((mapPacket.snap_index / Math.max(1, mapPacket.total_snaps)) * 100)
      : null,
    mapPacket,
    visionDetections,
    hazardData,
    wakeWordTriggered: bot.wake_word_triggered || false,
    wakeWordLabel: bot.wake_word_label || '',
    firstAidDelivered: bot.first_aid_status?.delivered || bot.first_aid_delivered || false,
    location: {
      x: typeof mapPacket?.x_coord === 'number' ? Math.min(1, Math.max(0, mapPacket.x_coord)) : meta.location.x,
      y: typeof mapPacket?.y_coord === 'number' ? Math.min(1, Math.max(0, mapPacket.y_coord)) : meta.location.y,
    },
    color: meta.color,
    icon: meta.icon,
    tasks: [
      bot.status ? `${bot.status.toLowerCase()} mode` : 'Idle',
      mapPacket?.has_door ? 'Door detected' : null,
      bot.wake_word_triggered ? `Wake word: ${bot.wake_word_label}` : null,
      hazardData?.gas_alert ? `Gas alert ${hazardData.gas_ppm} ppm` : null,
      bot.first_aid_status?.delivered ? 'First aid delivered' : null,
    ].filter(Boolean),
  };
}

function mapBackendIncident(incident) {
  return {
    id: incident.id ?? `${incident.type}-${Math.random().toString(16).slice(2)}`,
    type: (incident.type || 'incident').toLowerCase(),
    title: incident.title || 'Telemetry event',
    sub: `${incident.bot_id || 'Unknown'} · ${incident.message || incident.detail || 'Event received'}`,
    time: formatTime(incident.timestamp),
    severity: SEVERITY_MAP[incident.severity] || 'info',
    icon: ICON_MAP[incident.type] || 'information-circle',
  };
}

function mapBackendAlert(incident) {
  return {
    id: `alert-${incident.id}`,
    type: incident.type?.toLowerCase() || 'alert',
    severity: incident.severity === 'HIGH' ? 'warning' : 'info',
    title: incident.title || 'Alert generated',
    detail: incident.message || incident.detail || 'Live telemetry alert',
    bot: incident.bot_id || 'Unknown',
    time: formatTime(incident.timestamp),
    icon: ICON_MAP[incident.type] || 'alert-triangle',
  };
}

function applyTelemetryPayload(
  payload,
  setBots,
  setAlerts,
  setIncidents,
  setNotifications,
  setUnreadCount,
  setEmergencyStatus,
  setScenarioIndex,
  setScenarioCount,
  setScenarioName,
) {
  if (!payload || typeof payload !== 'object') {
    return;
  }

  if (typeof payload.scenario_index === 'number') {
    setScenarioIndex(payload.scenario_index);
  }
  if (typeof payload.scenario_count === 'number') {
    setScenarioCount(payload.scenario_count);
  }
  if (typeof payload.scenario_name === 'string') {
    setScenarioName(payload.scenario_name);
  }

  if (payload.type === 'TELEMETRY_FRAME') {
    if (Array.isArray(payload.bots)) {
      setBots(payload.bots.map(mapBackendBot));
    }

    if (Array.isArray(payload.incidents)) {
      const mappedIncidents = payload.incidents.map(mapBackendIncident).slice(0, 20);
      setIncidents(mappedIncidents);
      setAlerts(mappedIncidents.filter((incident) => incident.severity === 'warning' || incident.severity === 'info').map(mapBackendAlert));
      setNotifications((current) => [
        ...mappedIncidents.map((incident) => ({
          id: `notif-${incident.id}`,
          title: incident.title,
          detail: incident.sub,
          time: incident.time,
          severity: incident.severity,
          icon: incident.icon,
          type: 'incident',
        })),
        ...current,
      ].slice(0, 30));
      setUnreadCount((count) => count + mappedIncidents.length);
    }

    if (payload.automatic_emergency_called || payload.emergency_type) {
      const notification = {
        id: `emergency-${Date.now()}`,
        title: 'AUTOMATIC EMERGENCY DISPATCH TRIGGERED',
        detail: `Services notified: ${payload.emergency_type || 'UNKNOWN'}`,
        time: new Date().toISOString(),
        severity: 'warning',
        icon: 'warning',
        type: 'emergency',
      };
      setNotifications((current) => [notification, ...current].slice(0, 30));
      setUnreadCount((count) => count + 1);
      setEmergencyStatus({
        triggered: true,
        mode: 'AUTOMATIC',
        emergency_type: payload.emergency_type,
        services_notified: ['FIRE', 'POLICE', 'AMBULANCE'],
        timestamp: new Date().toISOString(),
      });
    }

    return;
  }

  if (payload.type === 'EMERGENCY_STATUS') {
    const notification = {
      id: `emergency-status-${payload.timestamp}`,
      title: `${payload.mode === 'AUTOMATIC' ? 'Automatic' : 'Manual'} Emergency Dispatch`,
      detail: `Services notified: ${payload.services_notified?.join(', ') || 'None'}`,
      time: payload.timestamp,
      severity: 'warning',
      icon: 'warning',
      type: 'emergency',
    };
    setNotifications((current) => [notification, ...current].slice(0, 30));
    setUnreadCount((count) => count + 1);
    setEmergencyStatus(payload);
    return;
  }

  if (Array.isArray(payload.bots)) {
    setBots(payload.bots.map(mapBackendBot));
  }

  if (Array.isArray(payload.alerts)) {
    setAlerts(payload.alerts);
  }

  if (Array.isArray(payload.incidents)) {
    setIncidents(payload.incidents);
  }

  if (payload.bot && payload.bot.bot_id) {
    setBots((current) => current.map((bot) => (bot.id === payload.bot.bot_id ? { ...bot, ...mapBackendBot(payload.bot) } : bot)));
  }

  if (payload.alert && payload.alert.id) {
    setAlerts((current) => [payload.alert, ...current].slice(0, 20));
  }

  if (payload.incident && payload.incident.id) {
    setIncidents((current) => [mapBackendIncident(payload.incident), ...current].slice(0, 20));
  }
}

export function useTelemetry() {
  const [bots, setBots] = useState(initialBots);
  const [alerts, setAlerts] = useState(initialAlerts);
  const [incidents, setIncidents] = useState(initialIncidents);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [emergencyStatus, setEmergencyStatus] = useState(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState(null);
  const [scenarioIndex, setScenarioIndex] = useState(1);
  const [scenarioCount, setScenarioCount] = useState(4);
  const [scenarioName, setScenarioName] = useState('Normal Operation');
  const socketRef = useRef(null);
  const retryRef = useRef(null);
  const mountedRef = useRef(true);

  const API_BASE = 'http://localhost:8000/api/v1';

  const loadCurrentScenario = async () => {
    try {
      const response = await fetch(`${API_BASE}/test/current-scenario`);
      const data = await response.json();
      setScenarioIndex(data.scenario_index);
      setScenarioCount(data.scenario_count);
      setScenarioName(data.scenario_name);
    } catch (err) {
      console.warn('[AEGIS] Failed to load current scenario', err);
    }
  };

  const cycleScenario = async () => {
    try {
      const response = await fetch(`${API_BASE}/test/next-scenario`, { method: 'POST' });
      const data = await response.json();
      setScenarioIndex(data.scenario_index);
      setScenarioCount(data.scenario_count);
      setScenarioName(data.scenario_name);
    } catch (err) {
      console.warn('[AEGIS] Failed to cycle scenario', err);
    }
  };

  useEffect(() => {
    mountedRef.current = true;

    const connect = () => {
      if (!mountedRef.current) {
        return;
      }

      const socket = new WebSocket(TELEMETRY_WS_URL);
      socketRef.current = socket;

      socket.onopen = () => {
        if (!mountedRef.current) return;
        setConnected(true);
        setError(null);
        console.log('[AEGIS] Telemetry WebSocket connected');
      };

      socket.onmessage = (event) => {
        if (!mountedRef.current) return;

        try {
          const payload = JSON.parse(event.data);
          applyTelemetryPayload(
            payload,
            setBots,
            setAlerts,
            setIncidents,
            setNotifications,
            setUnreadCount,
            setEmergencyStatus,
            setScenarioIndex,
            setScenarioCount,
            setScenarioName,
          );
        } catch (err) {
          console.warn('[AEGIS] Telemetry parse error', err);
        }
      };

      socket.onerror = (event) => {
        if (!mountedRef.current) return;
        const message = event?.message || 'WebSocket failed';
        setError(message);
        console.warn('[AEGIS] Telemetry socket error', message);
      };

      socket.onclose = () => {
        if (!mountedRef.current) return;
        setConnected(false);
        retryRef.current = setTimeout(connect, RECONNECT_MS);
        console.log('[AEGIS] Telemetry socket closed, retrying...');
      };
    };

    loadCurrentScenario();
    connect();

    return () => {
      mountedRef.current = false;
      if (retryRef.current) {
        clearTimeout(retryRef.current);
      }
      if (socketRef.current) {
        socketRef.current.close();
      }
    };
  }, []);

  const markNotificationsRead = () => {
    setUnreadCount(0);
  };

  const clearNotifications = () => {
    setNotifications([]);
    setUnreadCount(0);
  };

  return {
    bots,
    alerts,
    incidents,
    notifications,
    unreadCount,
    emergencyStatus,
    connected,
    error,
    scenarioIndex,
    scenarioCount,
    scenarioName,
    cycleScenario,
    markNotificationsRead,
    clearNotifications,
  };
}
