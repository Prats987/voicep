import { motion } from 'motion/react';
import { ArrowRight, Mic } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

export default function Onboarding() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen flex flex-col items-center justify-between px-8 py-16 text-center bg-background relative overflow-hidden">
      {/* Ambient Background */}
      <div className="absolute inset-0 z-0 pointer-events-none">
        <div className="absolute top-[-10%] right-[-10%] w-96 h-96 bg-secondary/10 blur-[120px] rounded-full"></div>
        <div className="absolute bottom-[-5%] left-[-10%] w-[500px] h-[500px] bg-tertiary/5 blur-[150px] rounded-full"></div>
      </div>

      <div className="relative z-10 w-full max-w-md flex flex-col items-center flex-1 justify-between">
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-2"
        >
          <div className="flex items-center justify-center mb-6">
            <div className="relative w-16 h-16 bg-surface-highest rounded-2xl flex items-center justify-center border border-white/5 shadow-xl">
              <Mic className="text-primary w-8 h-8" />
            </div>
          </div>
          <h1 className="font-headline text-4xl font-bold tracking-tighter text-on-surface">
            VoicePay
          </h1>
        </motion.div>

        <motion.div 
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 0.2 }}
          className="w-full space-y-12"
        >
          <div className="relative w-full h-48 flex items-center justify-center glass-panel rounded-[40px]">
            <div className="flex items-end gap-1.5 h-24">
              {[0.4, 0.6, 1, 0.7, 0.8, 0.4, 0.6, 0.3].map((opacity, i) => (
                <div 
                  key={i} 
                  className="w-2 rounded-full bg-primary" 
                  style={{ 
                    height: `${opacity * 100}%`,
                    opacity: opacity * 0.8
                  }} 
                />
              ))}
            </div>
          </div>

          <div className="space-y-4">
            <h2 className="font-headline text-2xl font-semibold text-on-surface">
              No PIN. No Password. <br /> <span className="text-secondary">Just Speak.</span>
            </h2>
            <p className="text-on-surface-variant font-medium text-sm tracking-wide max-w-[280px] mx-auto leading-relaxed">
              Secure your transactions with the unique biometric signature of your vocal patterns.
            </p>
          </div>
        </motion.div>

        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.4 }}
          className="w-full space-y-8"
        >
          <button 
            onClick={() => navigate('/signup')}
            className="w-full py-5 px-6 rounded-2xl sonic-gradient text-white font-headline font-bold text-lg shadow-lg shadow-primary/20 active:scale-[0.98] transition-all flex items-center justify-center gap-2"
          >
            Get Started
            <ArrowRight className="w-5 h-5" />
          </button>

          <div className="space-y-4">
            <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface-variant/70">
              Supports 9 Indian Languages
            </span>
            <div className="flex flex-wrap justify-center gap-3">
              {['Hindi', 'English', 'Tamil', 'Telugu', 'Kannada', 'Marathi'].map((lang) => (
                <div key={lang} className="flex flex-col items-center gap-1">
                  <div className="w-10 h-10 rounded-full bg-surface-highest border border-white/5 flex items-center justify-center text-xs font-bold text-on-surface-variant hover:text-primary transition-colors cursor-pointer">
                    {lang[0]}
                  </div>
                  <span className="text-[9px] font-medium text-on-surface-variant">{lang}</span>
                </div>
              ))}
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
