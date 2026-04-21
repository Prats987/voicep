import { motion } from 'motion/react';
import { ArrowLeft, Box, Cpu, Database, ExternalLink, Link as LinkIcon, ShieldCheck } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

export default function BlockchainExplorer() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <button 
          onClick={() => navigate(-1)}
          className="text-primary mr-4"
        >
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-xl font-bold tracking-tighter text-on-surface font-headline">Blockchain Explorer</h1>
      </header>

      <main className="flex-1 flex flex-col px-6 pt-24 pb-12 max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-8"
        >
          {/* Block Header */}
          <div className="glass-panel p-6 rounded-[32px] border-primary/20 bg-primary/5 space-y-4 relative overflow-hidden">
            <div className="absolute -right-4 -top-4 opacity-10">
              <Database className="w-24 h-24" />
            </div>
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-primary/20 flex items-center justify-center text-primary">
                <Box className="w-6 h-6" />
              </div>
              <div>
                <h2 className="text-lg font-headline font-bold">Block #8,429,102</h2>
                <p className="text-[10px] font-bold uppercase tracking-widest text-primary">Validated 2m ago</p>
              </div>
            </div>
          </div>

          {/* Transaction Details */}
          <section className="space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-widest text-on-surface-variant px-1">Transaction Details</h3>
            <div className="glass-panel rounded-[32px] p-6 border-white/5 space-y-6">
              <DetailRow label="Transaction Hash" value="0x7a2f...92e1" mono />
              <DetailRow label="Status" value="Confirmed" status="success" />
              <DetailRow label="Timestamp" value="Apr 09, 2026 10:45:12 AM" />
              <DetailRow label="From" value="0x4f...2e1a" mono />
              <DetailRow label="To" value="0x1c...3d4e" mono />
              <DetailRow label="Value" value="1,200.00 VPAY" />
              <DetailRow label="Gas Fee" value="0.000042 VPAY" />
            </div>
          </section>

          {/* Proof of Voice */}
          <section className="space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-widest text-on-surface-variant px-1">Proof of Voice (PoV)</h3>
            <div className="glass-panel rounded-[32px] p-6 border-secondary/20 bg-secondary/5 space-y-4">
              <div className="flex items-center gap-3">
                <ShieldCheck className="w-5 h-5 text-secondary" />
                <span className="text-sm font-bold text-on-surface">Vocal Biometric Verification</span>
              </div>
              <div className="space-y-2">
                <div className="flex justify-between text-[10px] font-bold uppercase tracking-widest text-on-surface-variant/60">
                  <span>Vocal Hash Signature</span>
                  <span>Match Confidence</span>
                </div>
                <div className="flex justify-between items-end">
                  <span className="text-xs font-mono text-secondary">v_sig_9921_f4...</span>
                  <span className="text-xl font-headline font-bold text-secondary">99.8%</span>
                </div>
              </div>
            </div>
          </section>

          {/* Network Nodes */}
          <section className="space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-widest text-on-surface-variant px-1">Validation Nodes</h3>
            <div className="grid grid-cols-2 gap-3">
              {['Mumbai-01', 'Singapore-04', 'London-02', 'NewYork-09'].map((node, i) => (
                <div key={i} className="bg-surface-lowest p-4 rounded-2xl border border-white/5 flex items-center gap-3">
                  <Cpu className="w-4 h-4 text-on-surface-variant" />
                  <span className="text-xs font-medium text-on-surface-variant">{node}</span>
                </div>
              ))}
            </div>
          </section>

          <button className="w-full h-14 bg-surface-highest rounded-xl flex items-center justify-center gap-2 text-on-surface font-bold text-sm hover:bg-surface-high transition-all">
            <ExternalLink className="w-4 h-4" />
            View on Public Ledger
          </button>
        </motion.div>
      </main>

      {/* Decorative Background */}
      <div className="fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-full h-full opacity-[0.02] pointer-events-none -z-10">
        <LinkIcon className="w-full h-full rotate-45" />
      </div>
    </div>
  );
}

function DetailRow({ label, value, mono, status }: { label: string, value: string, mono?: boolean, status?: string }) {
  return (
    <div className="space-y-1">
      <p className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant/60">{label}</p>
      <div className="flex items-center gap-2">
        {status === 'success' && <div className="w-1.5 h-1.5 rounded-full bg-primary"></div>}
        <p className={`text-sm font-bold ${mono ? 'font-mono text-primary' : 'text-on-surface'} ${status === 'success' ? 'text-primary' : ''}`}>
          {value}
        </p>
      </div>
    </div>
  );
}
