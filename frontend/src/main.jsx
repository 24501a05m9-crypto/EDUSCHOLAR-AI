import { getWebInstrumentations, initializeFaro } from '@grafana/faro-web-sdk';

initializeFaro({
  url: 'https://faro-collector-prod-ap-south-1.grafana.net/collect/a56e58e5d1cbec40c4e7e60eb269b0c8',
  app: {
    name: 'eduscholar-AI',
    version: '1.0.0',
    environment: 'production',
  },
  instrumentations: [
    ...getWebInstrumentations(),
  ],
});

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import './styles/tokens.css';
import './styles/global.css';
import './styles/components.css';
import './styles/public.css';
import './styles/dashboard.css';
import './styles/profile.css';
import './styles/notifications.css';
import './styles/ai.css';
import App from './App';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
);
