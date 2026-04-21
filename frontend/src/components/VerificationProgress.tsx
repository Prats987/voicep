import { motion, AnimatePresence } from 'motion/react';
import { Shield, Check, Loader2, Lock, Mic2, UserCheck } from 'lucide-react';
import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { getFlowState } from '../lib/flowStore';

export default function VerificationProgress() {
  const navigate = useNavigate();
  const flow = getFlowState();
  const gateMap = {
    liveness: { label: 'Liveness Detection', icon: Mic2 },
    tone: { label: 'Tone Analysis', icon: Shield },
    voiceprint: { label: 'Voiceprint Matching', icon: UserCheck },
    blockchain: { label: 'Blockchain Validation', icon: Lock },
  };
  const order = flow.paymentSession?.gatesPassed?.length ? flow.paymentSession.gatesPassed : ['liveness', 'tone', 'voiceprint', 'blockchain'];
  const [gates, setGates] = useState([
    ...order.map((key, index) => ({
      id: index + 1,
      label: gateMap[key as keyof typeof gateMap]?.label || 'Security Check',
      status: index === 0 ? 'loading' : 'pending',
      icon: gateMap[key as keyof typeof gateMap]?.icon || Shield,
    })),
  ]);

  useEffect(() => {
    const processGates = async () => {
      for (let i = 0; i < gates.length; i++) {
        await new Promise(resolve => setTimeout(resolve, 1200));
        setGates(prev => prev.map((g, idx) => 
          idx === i ? { ...g, status: 'success' } : 
          idx === i + 1 ? { ...g, status: 'loading' } : g
        ));
      }
      setTimeout(() => {
        navigate('/payment-confirmation');
      }, 800);
    };

    processGates();
  }, [navigate]);

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <main className="flex-1 flex flex-col items-center justify-center px-8 text-center max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          className="space-y-12 w-full"
        >
          <div className="space-y-4">
            <div className="relative w-24 h-24 mx-auto">
              <div className="absolute inset-0 bg-primary/20 rounded-full blur-xl animate-pulse"></div>
              <div className="relative w-full h-full rounded-3xl bg-surface-highest border border-white/5 flex items-center justify-center text-primary shadow-2xl">
                <Shield className="w-10 h-10" />
              </div>
            </div>
            <h2 className="text-3xl font-headline font-bold tracking-tight">Verifying Identity</h2>
            <p className="text-on-surface-variant">Processing multi-gate biometric authentication...</p>
          </div>

          <div className="space-y-3 w-full">
            {gates.map((gate, i) => (
              <motion.div
                key={gate.id}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.1 }}
                className={`p-5 rounded-2xl border flex items-center justify-between transition-all duration-500 ${
                  gate.status === 'success' ? 'bg-primary/10 border-primary/30' : 
                  gate.status === 'loading' ? 'bg-surface-high border-primary/20 shadow-lg shadow-primary/5' : 
                  'bg-surface-low border-white/5 opacity-50'
                }`}
              >
                <div className="flex items-center gap-4">
                  <div className={`w-10 h-10 rounded-xl flex items-center justify-center ${
                    gate.status === 'success' ? 'bg-primary text-white' : 
                    gate.status === 'loading' ? 'bg-primary/20 text-primary' : 
                    'bg-surface-highest text-on-surface-variant'
                  }`}>
                    <gate.icon className="w-5 h-5" />
                  </div>
                  <span className={`font-bold tracking-tight ${gate.status === 'loading' ? 'text-on-surface' : 'text-on-surface-variant'}`}>
                    {gate.label}
                  </span>
                </div>
                
                <AnimatePresence mode="wait">
                  {gate.status === 'loading' && (
                    <motion.div
                      key="loading"
                      initial={{ opacity: 0, rotate: 0 }}
                      animate={{ opacity: 1, rotate: 360 }}
                      exit={{ opacity: 0 }}
                      transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
                    >
                      <Loader2 className="w-5 h-5 text-primary" />
                    </motion.div>
                  )}
                  {gate.status === 'success' && (
                    <motion.div
                      key="success"
                      initial={{ opacity: 0, scale: 0.5 }}
                      animate={{ opacity: 1, scale: 1 }}
                      className="text-primary"
                    >
                      <Check className="w-6 h-6" />
                    </motion.div>
                  )}
                </AnimatePresence>
              </motion.div>
            ))}
          </div>

          <div className="pt-8">
            <div className="flex items-center justify-center gap-2 text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface-variant/40">
              <div className="w-1.5 h-1.5 rounded-full bg-primary animate-ping"></div>
              Secure Node: Bangalore-04
            </div>
          </div>
        </motion.div>
      </main>

      {/* Background Decorative Rings */}
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[500px] h-[500px] border border-white/5 rounded-full -z-10"></div>
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[700px] h-[700px] border border-white/5 rounded-full -z-10 opacity-50"></div>
    </div>
  );
}
