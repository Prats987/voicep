import { motion } from 'motion/react';
import { Bell, Grid, History, Mic, Settings, Users, Wallet } from 'lucide-react';
import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { getFlowState } from '../lib/flowStore';
import { ttsManager } from '../lib/ttsManager';
import { useCallback } from 'react';
import { useWakeWord } from '../lib/useWakeWord';

export default function Home() {
  const navigate = useNavigate();
  const flow = getFlowState();
  const lang = flow.language === 'hi' ? 'hi' : 'en';

  useEffect(() => {
    const cleanup = ttsManager.speak(
      lang === 'hi'
        ? 'भुगतान शुरू करने के लिए टैप टू पे दबाएं।'
        : 'Tap to Pay to start payment.',
      lang,
    );

    return () => {
      cleanup();
      ttsManager.cancel();
    };
  }, [lang]);

  const handleWake = useCallback(() => {
    ttsManager.cancel();
    navigate('/payment-command');
  }, [navigate]);

  const { isListening: wakeListening } = useWakeWord({
    userId: flow.userId || 'user_001',
    onWake: handleWake,
    lang,
    enabled: true,
  });
  
  return (
    <div className="min-h-screen bg-background text-on-surface pb-32">
      {/* Top Bar */}
      <header className="fixed top-0 w-full z-50 flex justify-between items-center px-6 py-4 bg-background/80 backdrop-blur-md">
        <div className="flex items-center gap-3">
          <button 
            onClick={() => navigate('/quick-actions')}
            className="p-2 rounded-xl bg-surface-highest text-primary hover:bg-surface-high transition-colors"
          >
            <Grid className="w-5 h-5" />
          </button>
          <h1 className="text-2xl font-bold tracking-tighter text-on-surface font-headline">VoicePay</h1>
        </div>
        <button 
          onClick={() => navigate('/notifications')}
          className="p-2 rounded-xl bg-surface-highest text-primary hover:bg-surface-high transition-colors"
        >
          <Bell className="w-5 h-5" />
        </button>
      </header>

      <main className="pt-24 px-6 max-w-2xl mx-auto space-y-8">
        {/* Welcome */}
        <section>
          <p className="text-on-surface-variant font-medium tracking-wide mb-1">Good morning,</p>
          <h2 className="text-3xl font-headline font-bold tracking-tight">Alex Sterling</h2>
        </section>

        {/* Balance Card */}
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="relative overflow-hidden rounded-[32px] bg-gradient-to-br from-primary to-primary-dim p-8 text-white h-48 flex flex-col justify-between shadow-2xl"
        >
          <div className="absolute top-0 right-0 w-64 h-64 bg-white/10 rounded-full -mr-24 -mt-24 blur-3xl"></div>
          <div className="flex justify-between items-start relative z-10">
            <div>
              <span className="text-xs font-bold uppercase tracking-widest opacity-80 text-white">Current Balance</span>
              <div className="text-4xl font-headline font-bold mt-1">₹ 45,000.00</div>
            </div>
            <div className="bg-black/20 p-2 rounded-full backdrop-blur-md">
              <Wallet className="w-6 h-6 text-white" />
            </div>
          </div>
          <div className="flex items-center gap-2 relative z-10 bg-white/20 self-start px-4 py-2 rounded-full backdrop-blur-sm">
            <ShieldCheck className="w-4 h-4 text-white" />
            <span className="text-[11px] font-bold uppercase tracking-widest text-white">Secured on blockchain</span>
          </div>
        </motion.div>

        {/* Voice Pay Action */}
        <section className="flex flex-col items-center justify-center py-4">
          <div className="relative">
            <div className="absolute inset-0 bg-primary/20 rounded-full animate-ping"></div>
            <div className="absolute inset-0 bg-secondary/10 rounded-full scale-125"></div>
            <button 
              // onClick={() => navigate('/payment-command')}
              onClick={() => {
    ttsManager.cancel(); // ← Stop home screen TTS immediately
    navigate('/payment-command');
  }}
              className="relative z-10 w-32 h-32 rounded-full bg-gradient-to-b from-primary to-primary-dim voice-glow flex flex-col items-center justify-center border-4 border-surface shadow-2xl transition-transform active:scale-90 duration-200"
            >
              <Mic className="w-12 h-12 text-white" />
            </button>
          </div>
          {/* <p className="mt-6 text-primary font-headline font-semibold tracking-widest uppercase text-sm">Tap to Pay</p> */}
          <p className="mt-6 text-primary font-headline font-semibold tracking-widest uppercase text-sm">Tap to Pay</p>
          <p className="mt-1 text-on-surface-variant text-[10px] tracking-widest uppercase">
            {wakeListening ? '● Listening for "Hey VoicePay"' : 'Say "Hey VoicePay" to start'}
          </p>
        </section>

        {/* Quick Actions */}
        <section className="grid grid-cols-4 gap-4">
          {[
            { icon: History, label: 'History', action: () => navigate('/transaction-history') },
            { icon: Users, label: 'Contacts', action: () => navigate('/contacts') },
            { icon: Settings, label: 'Settings', action: () => navigate('/settings') },
            { icon: HelpCircle, label: 'Help' }
          ].map((item, i) => (
            <button 
              key={i} 
              onClick={item.action}
              className="flex flex-col items-center gap-2"
            >
              <div className="w-14 h-14 rounded-2xl bg-surface-low flex items-center justify-center text-primary-dim hover:bg-surface-highest transition-colors">
                <item.icon className="w-6 h-6" />
              </div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-on-surface-variant">{item.label}</span>
            </button>
          ))}
        </section>

        {/* Recent Transactions */}
        <section className="space-y-6">
          <div className="flex justify-between items-center">
            <h3 className="font-headline font-bold text-lg tracking-tight">Recent Transactions</h3>
            <button 
              onClick={() => navigate('/transaction-history')}
              className="text-primary text-xs font-bold tracking-widest uppercase hover:underline"
            >
              View All
            </button>
          </div>
          <div className="space-y-3">
            {[
              { name: 'Sarah Miller', time: '10:45 AM', amount: '-₹ 1,200.00', type: 'Voice Verified', status: 'Success' },
              { name: 'Starbucks Coffee', time: '08:20 AM', amount: '-₹ 450.00', type: 'NFC Pay', status: 'Success' },
              { name: 'David Chen', time: 'Yesterday', amount: '+₹ 15,000.00', type: 'Recurring', status: 'Success' }
            ].map((tx, i) => (
              <div 
                key={i} 
                onClick={() => navigate('/blockchain-explorer')}
                className="flex items-center justify-between p-4 rounded-3xl bg-surface-low hover:bg-surface-high transition-colors cursor-pointer"
              >
                <div className="flex items-center gap-4">
                  <div className="w-12 h-12 rounded-2xl bg-surface-highest flex items-center justify-center text-primary font-bold">
                    {tx.name[0]}
                  </div>
                  <div>
                    <p className="font-bold text-on-surface">{tx.name}</p>
                    <p className="text-xs text-on-surface-variant">{tx.time} • {tx.type}</p>
                  </div>
                </div>
                <div className="text-right">
                  <p className={`font-headline font-bold ${tx.amount.startsWith('+') ? 'text-primary' : 'text-on-surface'}`}>{tx.amount}</p>
                  <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[9px] font-bold uppercase bg-primary/10 text-primary">{tx.status}</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      </main>

      {/* Bottom Nav */}
      <nav className="fixed bottom-0 left-0 w-full z-50 flex justify-around items-center px-4 pb-8 pt-4 bg-surface/80 backdrop-blur-xl rounded-t-[32px] shadow-2xl border-t border-white/5">
        <button className="flex flex-col items-center justify-center text-primary bg-surface-highest rounded-2xl px-4 py-2 transition-all">
          <HomeIcon className="w-6 h-6" />
          <span className="text-[11px] font-medium uppercase tracking-widest mt-1">Home</span>
        </button>
        <button 
          onClick={() => navigate('/transaction-history')}
          className="flex flex-col items-center justify-center text-on-surface-variant/40 px-4 py-2 hover:text-primary transition-all"
        >
          <History className="w-6 h-6" />
          <span className="text-[11px] font-medium uppercase tracking-widest mt-1">History</span>
        </button>
        <button 
          onClick={() => navigate('/contacts')}
          className="flex flex-col items-center justify-center text-on-surface-variant/40 px-4 py-2 hover:text-primary transition-all"
        >
          <Users className="w-6 h-6" />
          <span className="text-[11px] font-medium uppercase tracking-widest mt-1">Contacts</span>
        </button>
        <button 
          onClick={() => navigate('/settings')}
          className="flex flex-col items-center justify-center text-on-surface-variant/40 px-4 py-2 hover:text-primary transition-all"
        >
          <Settings className="w-6 h-6" />
          <span className="text-[11px] font-medium uppercase tracking-widest mt-1">Settings</span>
        </button>
      </nav>
    </div>
  );
}

function ShieldCheck({ className }: { className?: string }) {
  return <ShieldCheckIcon className={className} />;
}

import { ShieldCheck as ShieldCheckIcon, HelpCircle, Home as HomeIcon } from 'lucide-react';
