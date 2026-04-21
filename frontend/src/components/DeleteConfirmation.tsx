import { motion } from 'motion/react';
import { ArrowLeft, Trash2, AlertTriangle, ShieldX, X } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

export default function DeleteConfirmation() {
  const navigate = useNavigate();
  const [confirmText, setConfirmText] = useState('');

  const isConfirmed = confirmText.toLowerCase() === 'delete';

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <button 
          onClick={() => navigate('/settings')}
          className="text-primary mr-4"
        >
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-xl font-bold tracking-tighter text-on-surface font-headline">Delete Account</h1>
      </header>

      <main className="flex-1 flex flex-col items-center justify-center px-8 text-center max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          className="space-y-12 w-full"
        >
          <div className="space-y-6">
            <div className="relative w-24 h-24 mx-auto">
              <div className="absolute inset-0 bg-error-container/20 rounded-full blur-2xl"></div>
              <div className="relative w-full h-full rounded-3xl bg-error-container/10 border border-error/30 flex items-center justify-center text-error shadow-2xl">
                <Trash2 className="w-10 h-10" />
              </div>
            </div>
            <div className="space-y-2">
              <h2 className="text-3xl font-headline font-bold tracking-tight">Are you absolutely sure?</h2>
              <p className="text-on-surface-variant">This action is irreversible and will purge all your data.</p>
            </div>
          </div>

          <div className="glass-panel p-6 rounded-[32px] border-error/20 bg-error-container/5 space-y-4 text-left">
            <div className="flex items-start gap-4">
              <AlertTriangle className="w-6 h-6 text-error shrink-0" />
              <div className="space-y-3">
                <h4 className="font-bold text-on-surface">What happens next:</h4>
                <ul className="text-xs text-on-surface-variant space-y-2 list-disc ml-4 leading-relaxed">
                  <li>Your vocal biometric hash will be permanently deleted.</li>
                  <li>Access to your blockchain wallet will be lost forever.</li>
                  <li>All transaction history will be anonymized on the ledger.</li>
                  <li>You will be immediately signed out of all devices.</li>
                </ul>
              </div>
            </div>
          </div>

          <div className="space-y-6">
            <div className="space-y-2 text-left">
              <label className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant ml-1">
                Type "DELETE" to confirm
              </label>
              <input 
                type="text" 
                value={confirmText}
                onChange={(e) => setConfirmText(e.target.value)}
                placeholder="DELETE"
                className="w-full h-16 bg-surface-lowest border-none rounded-xl px-6 text-xl font-headline font-bold text-error placeholder:text-on-surface-variant/20 focus:ring-2 focus:ring-error/30 transition-all outline-none"
              />
            </div>

            <div className="flex flex-col gap-4">
              <button 
                disabled={!isConfirmed}
                onClick={() => navigate('/')}
                className={`h-16 w-full rounded-xl font-headline font-bold text-white text-lg flex items-center justify-center gap-3 transition-all ${
                  isConfirmed ? 'bg-error shadow-xl shadow-error/20 active:scale-[0.98]' : 'bg-surface-highest opacity-50 cursor-not-allowed'
                }`}
              >
                <ShieldX className="w-5 h-5" />
                Permanently Delete
              </button>
              <button 
                onClick={() => navigate('/settings')}
                className="h-16 w-full bg-surface-highest rounded-xl font-headline font-bold text-on-surface text-lg hover:bg-surface-high active:scale-[0.98] transition-all flex items-center justify-center gap-3"
              >
                <X className="w-5 h-5" />
                Cancel
              </button>
            </div>
          </div>
        </motion.div>
      </main>

      {/* Background Glow */}
      <div className="fixed -top-20 -right-20 w-80 h-80 bg-error-container/5 rounded-full blur-[100px] -z-10"></div>
    </div>
  );
}
