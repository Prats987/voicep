import { motion } from 'motion/react';
import { Mic } from 'lucide-react';
import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';

export default function Splash() {
  const navigate = useNavigate();

  useEffect(() => {
    const timer = setTimeout(() => {
      navigate('/onboarding');
    }, 3000);
    return () => clearTimeout(timer);
  }, [navigate]);

  return (
    <div className="min-h-screen flex flex-col items-center justify-center relative overflow-hidden bg-background">
      {/* Ambient Background */}
      <div className="absolute inset-0 z-0 pointer-events-none">
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[150%] h-[150%] opacity-20">
          <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,_var(--color-primary)_0%,_transparent_70%)]"></div>
        </div>
        <div className="absolute top-[-10%] right-[-10%] w-96 h-96 bg-secondary/10 blur-[120px] rounded-full"></div>
        <div className="absolute bottom-[-5%] left-[-10%] w-[500px] h-[500px] bg-tertiary/5 blur-[150px] rounded-full"></div>
      </div>

      <motion.div 
        initial={{ opacity: 0, scale: 0.8 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.8, ease: "easeOut" }}
        className="relative z-10 flex flex-col items-center"
      >
        <div className="relative mb-8">
          <div className="absolute -inset-4 bg-primary/20 blur-xl rounded-full"></div>
          <div className="relative w-24 h-24 bg-surface-highest rounded-3xl flex items-center justify-center shadow-2xl border border-white/5">
            <Mic className="w-12 h-12 text-primary" />
          </div>
        </div>
        
        <h1 className="font-headline text-6xl font-bold tracking-tighter text-on-surface mb-2">
          VoicePay
        </h1>
        <p className="font-headline text-xl text-primary/80 font-medium tracking-wide">
          Your Voice. Your Payment.
        </p>
      </motion.div>

      {/* Decorative Waveform */}
      <div className="absolute bottom-20 w-full flex items-end justify-center gap-1.5 h-12 opacity-30">
        {[0.1, 0.3, 0.2, 0.4, 0.1, 0.5, 0.3, 0.2, 0.4, 0.1, 0.6].map((delay, i) => (
          <motion.div
            key={i}
            animate={{ height: ['8px', '24px', '8px'] }}
            transition={{ duration: 1.5, repeat: Infinity, delay }}
            className="w-1 bg-primary rounded-full"
          />
        ))}
      </div>
    </div>
  );
}
