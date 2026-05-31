import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'react-hot-toast';
import {
  Activity,
  BarChart3,
  Database,
  LogOut,
  RefreshCw,
  Settings,
  Shield,
} from 'lucide-react';

import ConfigManager from '../components/ConfigManager';
import SessionMonitor from '../components/SessionMonitor';
import DatabaseManager from '../components/DatabaseManager';

const TABS = [
  { key: 'dashboard', label: 'Dashboard', icon: BarChart3 },
  { key: 'sessions', label: 'Sessions', icon: Activity },
  { key: 'database', label: 'Database', icon: Database },
  { key: 'config', label: 'Config', icon: Settings },
];

const AdminDashboard = () => {
  const navigate = useNavigate();

  const [adminToken, setAdminToken] = useState(localStorage.getItem('adminToken') || '');
  const [activeTab, setActiveTab] = useState('dashboard');

  const [users, setUsers] = useState([]);
  const [statistics, setStatistics] = useState(null);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [loadingStats, setLoadingStats] = useState(false);

  const [newCardKey, setNewCardKey] = useState('');
  const [batchCount, setBatchCount] = useState(5);
  const [batchPrefix, setBatchPrefix] = useState('');
  const [batchUsageLimit, setBatchUsageLimit] = useState(1);

  const requestConfig = useMemo(() => {
    if (!adminToken) {
      return {};
    }
    return { headers: { Authorization: `Bearer ${adminToken}` } };
  }, [adminToken]);

  const fetchUsers = async () => {
    setLoadingUsers(true);
    try {
      const response = await axios.get('/api/admin/users', requestConfig);
      setUsers(response.data);
    } catch (error) {
      toast.error('Failed to load users');
    } finally {
      setLoadingUsers(false);
    }
  };

  const fetchStatistics = async () => {
    setLoadingStats(true);
    try {
      const response = await axios.get('/api/admin/statistics', requestConfig);
      setStatistics(response.data);
    } catch (error) {
      toast.error('Failed to load statistics');
    } finally {
      setLoadingStats(false);
    }
  };

  useEffect(() => {
    fetchUsers();
    fetchStatistics();
    const timer = setInterval(fetchStatistics, 30000);
    return () => clearInterval(timer);
  }, [requestConfig]);

  const handleClearLoginState = () => {
    localStorage.removeItem('adminToken');
    setAdminToken('');
    toast.success('Login state cleared');
    navigate('/');
  };

  const handleGenerateCardKey = async (e) => {
    e.preventDefault();
    if (!newCardKey.trim()) {
      toast.error('Please enter card key');
      return;
    }

    try {
      await axios.post(
        '/api/admin/card-keys',
        { card_key: newCardKey, usage_limit: 1 },
        requestConfig
      );
      toast.success('Card key created');
      setNewCardKey('');
      fetchUsers();
      fetchStatistics();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to create card key');
    }
  };

  const handleBatchGenerate = async () => {
    if (batchCount <= 0 || batchCount > 100) {
      toast.error('Batch count must be between 1 and 100');
      return;
    }

    try {
      await axios.post(
        '/api/admin/batch-generate-keys',
        null,
        {
          ...requestConfig,
          params: {
            count: batchCount,
            prefix: batchPrefix,
            usage_limit: batchUsageLimit,
          },
        }
      );
      toast.success('Batch card keys created');
      fetchUsers();
      fetchStatistics();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to batch create card keys');
    }
  };

  const handleToggleUserStatus = async (userId, currentStatus) => {
    try {
      await axios.patch(`/api/admin/users/${userId}/toggle`, {}, requestConfig);
      toast.success(currentStatus ? 'User disabled' : 'User enabled');
      fetchUsers();
    } catch (error) {
      toast.error('Operation failed');
    }
  };

  const handleDeleteUser = async (userId) => {
    if (!window.confirm('Delete this user permanently?')) {
      return;
    }

    try {
      await axios.delete(`/api/admin/users/${userId}`, requestConfig);
      toast.success('User deleted');
      fetchUsers();
      fetchStatistics();
    } catch (error) {
      toast.error('Delete failed');
    }
  };

  const handleUpdateUsageLimit = async (userId, usageLimit) => {
    const numericLimit = Number(usageLimit);
    if (Number.isNaN(numericLimit) || numericLimit < 0) {
      toast.error('Usage limit must be >= 0');
      return;
    }

    try {
      await axios.patch(
        `/api/admin/users/${userId}/usage`,
        { usage_limit: numericLimit },
        requestConfig
      );
      toast.success('Usage updated');
      fetchUsers();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to update usage');
    }
  };

  const renderDashboard = () => (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl shadow-sm border p-4">
          <p className="text-sm text-gray-500">Total Users</p>
          <p className="text-2xl font-bold text-gray-900">{statistics?.users?.total ?? 0}</p>
        </div>
        <div className="bg-white rounded-xl shadow-sm border p-4">
          <p className="text-sm text-gray-500">Active Users</p>
          <p className="text-2xl font-bold text-green-600">{statistics?.users?.active ?? 0}</p>
        </div>
        <div className="bg-white rounded-xl shadow-sm border p-4">
          <p className="text-sm text-gray-500">Sessions</p>
          <p className="text-2xl font-bold text-blue-600">{statistics?.sessions?.total ?? 0}</p>
        </div>
        <div className="bg-white rounded-xl shadow-sm border p-4">
          <p className="text-sm text-gray-500">Word Jobs</p>
          <p className="text-2xl font-bold text-purple-600">{statistics?.word_formatter?.total ?? 0}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <form onSubmit={handleGenerateCardKey} className="bg-white rounded-xl shadow-sm border p-4 space-y-3">
          <h3 className="text-lg font-semibold text-gray-900">Create Card Key</h3>
          <input
            type="text"
            value={newCardKey}
            onChange={(e) => setNewCardKey(e.target.value)}
            placeholder="Custom card key"
            className="w-full px-3 py-2 border border-gray-300 rounded-lg"
          />
          <button
            type="submit"
            className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-2 rounded-lg"
          >
            Create
          </button>
        </form>

        <div className="bg-white rounded-xl shadow-sm border p-4 space-y-3">
          <h3 className="text-lg font-semibold text-gray-900">Batch Generate</h3>
          <div className="grid grid-cols-3 gap-2">
            <input
              type="number"
              min="1"
              max="100"
              value={batchCount}
              onChange={(e) => setBatchCount(Number(e.target.value))}
              className="px-3 py-2 border border-gray-300 rounded-lg"
              placeholder="Count"
            />
            <input
              type="text"
              value={batchPrefix}
              onChange={(e) => setBatchPrefix(e.target.value)}
              className="px-3 py-2 border border-gray-300 rounded-lg"
              placeholder="Prefix"
            />
            <input
              type="number"
              min="0"
              value={batchUsageLimit}
              onChange={(e) => setBatchUsageLimit(Number(e.target.value))}
              className="px-3 py-2 border border-gray-300 rounded-lg"
              placeholder="Usage"
            />
          </div>
          <button
            onClick={handleBatchGenerate}
            className="w-full bg-green-600 hover:bg-green-700 text-white font-semibold py-2 rounded-lg"
          >
            Generate
          </button>
        </div>
      </div>

      <div className="bg-white rounded-xl shadow-sm border overflow-hidden">
        <div className="px-4 py-3 border-b flex items-center justify-between">
          <h3 className="text-lg font-semibold text-gray-900">Users</h3>
          <button
            onClick={fetchUsers}
            className="inline-flex items-center gap-2 px-3 py-1.5 border rounded-lg text-sm"
          >
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50">
              <tr>
                <th className="text-left px-4 py-2">Card Key</th>
                <th className="text-left px-4 py-2">Status</th>
                <th className="text-left px-4 py-2">Usage</th>
                <th className="text-left px-4 py-2">Created</th>
                <th className="text-left px-4 py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loadingUsers ? (
                <tr>
                  <td className="px-4 py-6 text-gray-500" colSpan={5}>Loading users...</td>
                </tr>
              ) : users.length === 0 ? (
                <tr>
                  <td className="px-4 py-6 text-gray-500" colSpan={5}>No users</td>
                </tr>
              ) : (
                users.map((user) => (
                  <tr key={user.id} className="border-t">
                    <td className="px-4 py-2 font-mono text-xs">{user.card_key}</td>
                    <td className="px-4 py-2">{user.is_active ? 'Active' : 'Disabled'}</td>
                    <td className="px-4 py-2">
                      <div className="flex items-center gap-2">
                        <span>{user.usage_count || 0} / {user.usage_limit === 0 ? 'Unlimited' : user.usage_limit}</span>
                        <input
                          type="number"
                          min="0"
                          defaultValue={user.usage_limit ?? 0}
                          className="w-20 px-2 py-1 border rounded"
                          onBlur={(e) => handleUpdateUsageLimit(user.id, e.target.value)}
                        />
                      </div>
                    </td>
                    <td className="px-4 py-2">{new Date(user.created_at).toLocaleString('zh-CN')}</td>
                    <td className="px-4 py-2">
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => handleToggleUserStatus(user.id, user.is_active)}
                          className="px-2 py-1 border rounded"
                        >
                          {user.is_active ? 'Disable' : 'Enable'}
                        </button>
                        <button
                          onClick={() => handleDeleteUser(user.id)}
                          className="px-2 py-1 border rounded text-red-600"
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b shadow-sm">
        <div className="max-w-7xl mx-auto px-4 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Shield className="w-7 h-7 text-blue-600" />
            <h1 className="text-2xl font-bold text-gray-900">Admin Dashboard</h1>
          </div>
          <button
            onClick={handleClearLoginState}
            className="inline-flex items-center gap-2 px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-lg"
          >
            <LogOut className="w-4 h-4" /> Back
          </button>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-6 space-y-6">
        <div className="flex flex-wrap gap-2">
          {TABS.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => setActiveTab(tab.key)}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg border ${active ? 'bg-blue-600 text-white border-blue-600' : 'bg-white text-gray-700 border-gray-300'}`}
              >
                <Icon className="w-4 h-4" /> {tab.label}
              </button>
            );
          })}
        </div>

        {activeTab === 'dashboard' && renderDashboard()}
        {activeTab === 'sessions' && <SessionMonitor adminToken={adminToken} />}
        {activeTab === 'database' && <DatabaseManager adminToken={adminToken} />}
        {activeTab === 'config' && <ConfigManager adminToken={adminToken} />}

        {loadingStats && (
          <div className="text-sm text-gray-500">Refreshing statistics...</div>
        )}
      </main>
    </div>
  );
};

export default AdminDashboard;
