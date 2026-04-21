import { motion } from 'motion/react';
import { ArrowLeft, Search, UserPlus, Star, MoreVertical } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Contact, getContacts } from '../lib/api';

export default function Contacts() {
  const navigate = useNavigate();
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getContacts().then(setContacts).finally(() => setLoading(false));
  }, []);

  const filtered = useMemo(
    () =>
      contacts.filter(
        (c) => c.name.toLowerCase().includes(search.toLowerCase()) || c.id.toLowerCase().includes(search.toLowerCase())
      ),
    [contacts, search]
  );

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center justify-between px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <div className="flex items-center gap-4">
          <button 
            onClick={() => navigate('/home')}
            className="text-primary"
          >
            <ArrowLeft className="w-6 h-6" />
          </button>
          <h1 className="text-xl font-bold tracking-tighter text-on-surface font-headline">Contacts</h1>
        </div>
        <button className="text-primary hover:opacity-80 transition-opacity">
          <UserPlus className="w-6 h-6" />
        </button>
      </header>

      <main className="flex-1 flex flex-col px-6 pt-24 pb-12 max-w-md mx-auto w-full">
        <div className="space-y-8">
          {/* Search */}
          <div className="relative group">
            <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-on-surface-variant group-focus-within:text-primary transition-colors" />
            <input 
              type="text" 
              placeholder="Search name or ID..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full h-14 bg-surface-lowest border-none rounded-2xl pl-12 pr-4 text-on-surface placeholder:text-on-surface-variant/40 focus:ring-2 focus:ring-primary/30 transition-all outline-none"
            />
          </div>

          {/* Favorites */}
          <section className="space-y-4">
            <div className="flex items-center gap-2 px-1">
              <Star className="w-4 h-4 text-secondary fill-secondary" />
              <h3 className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Favorites</h3>
            </div>
            <div className="flex gap-4 overflow-x-auto pb-4 scrollbar-hide">
              {filtered.filter(c => c.favorite).map((contact, i) => (
                <motion.button
                  key={i}
                  initial={{ opacity: 0, scale: 0.8 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: i * 0.1 }}
                  className="flex flex-col items-center gap-2 shrink-0"
                >
                  <div className={`w-16 h-16 rounded-3xl ${contact.color} flex items-center justify-center text-on-surface font-bold text-xl border border-white/5 shadow-lg`}>
                    {contact.initial}
                  </div>
                  <span className="text-xs font-medium text-on-surface">{contact.name.split(' ')[0]}</span>
                </motion.button>
              ))}
            </div>
          </section>

          {/* All Contacts */}
          <section className="space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-widest text-on-surface-variant px-1">All Contacts</h3>
            <div className="space-y-2">
              {loading && <p className="text-sm text-on-surface-variant px-1">Loading contacts...</p>}
              {filtered.map((contact, i) => (
                <motion.div
                  key={i}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: i * 0.05 }}
                  className="glass-panel p-4 rounded-3xl flex items-center justify-between border-white/5 hover:bg-surface-high transition-colors cursor-pointer group"
                >
                  <div className="flex items-center gap-4">
                    <div className={`w-12 h-12 rounded-2xl ${contact.color} flex items-center justify-center text-on-surface font-bold border border-white/5 group-hover:scale-105 transition-transform`}>
                      {contact.initial}
                    </div>
                    <div>
                      <p className="font-bold text-on-surface">{contact.name}</p>
                      <p className="text-xs text-on-surface-variant">{contact.id}</p>
                    </div>
                  </div>
                  <button className="p-2 text-on-surface-variant hover:text-primary transition-colors">
                    <MoreVertical className="w-5 h-5" />
                  </button>
                </motion.div>
              ))}
            </div>
          </section>
        </div>
      </main>

      {/* Background Glow */}
      <div className="fixed bottom-[-10%] right-[-10%] w-96 h-96 bg-primary/5 blur-[120px] rounded-full -z-10"></div>
    </div>
  );
}
