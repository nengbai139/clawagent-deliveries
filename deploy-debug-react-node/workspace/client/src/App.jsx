import { useEffect, useState } from 'react';
import SessionsPage from './pages/SessionsPage.jsx';
import SessionDetail from './pages/SessionDetail.jsx';

function parseHash() {
  const raw = window.location.hash.replace(/^#/, '') || '/';
  const detail = raw.match(/^\/sessions\/([^/]+)$/);
  if (detail) {
    return { view: 'detail', id: decodeURIComponent(detail[1]) };
  }
  return { view: 'list' };
}

export default function App() {
  const [route, setRoute] = useState(parseHash);

  useEffect(() => {
    const onHashChange = () => setRoute(parseHash());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  if (route.view === 'detail') {
    return <SessionDetail id={route.id} />;
  }
  return <SessionsPage />;
}
