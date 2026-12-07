import React, { createContext, useContext, useState, useEffect } from 'react';
import api, { clearSession } from '../api';
const AuthContext = createContext();
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(localStorage.getItem('access_token'));
  const [loading, setLoading] = useState(Boolean(token));
  const [connectionError, setConnectionError] = useState(false);
  useEffect(() => {
    let active = true;
    if (!token) { setUser(null); setLoading(false); return; }
    setLoading(true); setConnectionError(false);
    api.get('/api/user/profile').then(({data}) => { if (active) setUser(data); })
      .catch(error => { if (active) { if (error.response?.status === 401) {clearSession();setToken(null);setUser(null);} else setConnectionError(true); } })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token]);
  const login = async (email, password) => {
    const {data} = await api.post('/api/auth/login', {email,password});
    clearSession();
    localStorage.setItem('access_token',data.access_token);localStorage.setItem('refresh_token',data.refresh_token);
    setUser(data.user);setLoading(true);setToken(data.access_token);
  };
  const signup = async (email,password,confirm_password) => (await api.post('/api/auth/signup',{email,password,confirm_password})).data;
  const logout = () => { clearSession();setToken(null);setUser(null);setLoading(false);setConnectionError(false); };
  return <AuthContext.Provider value={{user,token,loading,connectionError,login,signup,logout,setUser}}>{children}</AuthContext.Provider>;
}
export const useAuth = () => useContext(AuthContext);
