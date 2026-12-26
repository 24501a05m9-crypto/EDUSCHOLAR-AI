import { Outlet } from 'react-router-dom';
import Navbar from '../common/Navbar';
import Footer from '../common/Footer';

export default function PublicLayout({ user, onLogout }) {
  return (
    <div className="public-layout">
      <Navbar user={user} onLogout={onLogout} />
      <main className="public-main">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}
