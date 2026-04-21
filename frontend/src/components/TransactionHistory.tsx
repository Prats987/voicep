import { motion } from 'motion/react';
import { ArrowLeft, Filter, Download, Search, ArrowUpRight, ArrowDownLeft } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { getTransactions } from '../lib/api';
import { getFlowState } from '../lib/flowStore';

export default function TransactionHistory() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [transactions, setTransactions] = useState<{ id: number; name: string; amount: string; date: string }[]>([]);

  useEffect(() => {
    const load = async () => {
      try {
        const flow = getFlowState();
        const response = await getTransactions(flow.userId);
        const mapped = response.transactions.map((tx, i) => ({
          id: i + 1,
          name: tx.recipient,
          amount: `-₹ ${Number(tx.amount || 0).toFixed(2)}`,
          date: new Date((tx.timestamp || Date.now() / 1000) * 1000).toLocaleString(),
        }));
        setTransactions(mapped);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to load transactions.');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const filtered = useMemo(
    () => transactions.filter((tx) => tx.name.toLowerCase().includes(search.toLowerCase())),
    [search, transactions]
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
          <h1 className="text-xl font-bold tracking-tighter text-on-surface font-headline">History</h1>
        </div>
        <div className="flex gap-2">
          <button className="p-2 rounded-xl bg-surface-highest text-on-surface-variant hover:text-primary transition-colors">
            <Filter className="w-5 h-5" />
          </button>
          <button className="p-2 rounded-xl bg-surface-highest text-on-surface-variant hover:text-primary transition-colors">
            <Download className="w-5 h-5" />
          </button>
        </div>
      </header>

      <main className="flex-1 flex flex-col px-6 pt-24 pb-12 max-w-md mx-auto w-full">
        <div className="space-y-6">
          {/* Search */}
          <div className="relative group">
            <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-on-surface-variant group-focus-within:text-primary transition-colors" />
            <input 
              type="text" 
              placeholder="Search transactions..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full h-14 bg-surface-lowest border-none rounded-2xl pl-12 pr-4 text-on-surface placeholder:text-on-surface-variant/40 focus:ring-2 focus:ring-primary/30 transition-all outline-none"
            />
          </div>

          {/* List */}
          <div className="space-y-3">
            {loading && <p className="text-sm text-on-surface-variant">Loading transactions...</p>}
            {error && <p className="text-sm text-error">{error}</p>}
            {!loading && !filtered.length && <p className="text-sm text-on-surface-variant">No transactions found.</p>}
            {filtered.map((tx, i) => (
              <motion.div
                key={tx.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: i * 0.05 }}
                onClick={() => navigate('/blockchain-explorer')}
                className="glass-panel p-5 rounded-[32px] flex items-center justify-between border-white/5 hover:bg-surface-high transition-colors cursor-pointer group"
              >
                <div className="flex items-center gap-4">
                  <div className={`w-12 h-12 rounded-2xl flex items-center justify-center border border-white/5 ${
                    tx.amount.startsWith('+') ? 'bg-primary/10 text-primary' : 'bg-surface-highest text-on-surface-variant'
                  }`}>
                    {tx.amount.startsWith('+') ? <ArrowDownLeft className="w-6 h-6" /> : <ArrowUpRight className="w-6 h-6" />}
                  </div>
                  <div>
                    <p className="font-bold text-on-surface group-hover:text-primary transition-colors">{tx.name}</p>
                    <p className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">{tx.date}</p>
                  </div>
                </div>
                <div className="text-right">
                  <p className={`font-headline font-bold text-lg ${tx.amount.startsWith('+') ? 'text-primary' : 'text-on-surface'}`}>
                    {tx.amount}
                  </p>
                  <div className="flex items-center justify-end gap-1">
                    <div className="w-1 h-1 rounded-full bg-primary"></div>
                    <span className="text-[9px] font-bold uppercase tracking-widest text-on-surface-variant/60">Verified</span>
                  </div>
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </main>

      {/* Background Glow */}
      <div className="fixed top-[-10%] right-[-10%] w-96 h-96 bg-secondary/5 blur-[120px] rounded-full -z-10"></div>
    </div>
  );
}
