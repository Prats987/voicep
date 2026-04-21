import { motion } from 'motion/react';
import { ArrowLeft, Mic, ShieldAlert, RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

export default function SecurityChallenge() {
  const navigate = useNavigate();
  const [isRecording, setIsRecording] = useState(false);

  const challengePhrase = "The quick brown fox jumps over the lazy dog"; // Randomly generated in a real app

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <button 
          onClick={() => navigate('/verification-progress')}
          className="text-primary mr-4"
        >
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-xl font-bold tracking-tighter text-primary font-headline">Security Challenge</h1>
      </header>

      <main className="flex-1 flex flex-col items-center justify-center px-8 text-center max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-12 w-full"
        >
          <div className="space-y-4">
            <div className="w-20 h-20 rounded-3xl bg-secondary/10 mx-auto flex items-center justify-center text-secondary shadow-2xl shadow-secondary/10 border border-secondary/20">
              <ShieldAlert className="w-10 h-10" />
            </div>
            <h2 className="text-3xl font-headline font-bold tracking-tight">High-Value Transaction</h2>
            <p className="text-on-surface-variant">Please repeat the following phrase to confirm your identity for this large payment.</p>
          </div>

          <div className="glass-panel p-8 rounded-[40px] border-secondary/20 relative overflow-hidden">
            <div className="absolute top-0 left-0 w-full h-1 bg-secondary/20"></div>
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-secondary mb-6">Challenge Phrase</p>
            <h3 className="text-2xl font-headline font-bold text-on-surface italic leading-relaxed">
              "{challengePhrase}"
            </h3>
          </div>

          <div className="space-y-8">
            <div className="flex items-center justify-center gap-2 h-12">
              {[...Array(16)].map((_, i) => (
                <motion.div
                  key={i}
                  animate={{ height: isRecording ? [4, Math.random() * 40 + 4, 4] : 4 }}
                  transition={{ duration: 0.4, repeat: Infinity, delay: i * 0.05 }}
                  className="w-1 bg-secondary rounded-full"
                />
              ))}
            </div>

            <button 
              onMouseDown={() => setIsRecording(true)}
              onMouseUp={() => {
                setIsRecording(false);
                setTimeout(() => navigate('/payment-processing'), 1000);
              }}
              onTouchStart={() => setIsRecording(true)}
              onTouchEnd={() => {
                setIsRecording(false);
                setTimeout(() => navigate('/payment-processing'), 1000);
              }}
              className={`w-24 h-24 rounded-full mx-auto flex items-center justify-center transition-all duration-300 ${
                isRecording 
                  ? 'bg-secondary scale-110 shadow-[0_0_40px_rgba(169,143,253,0.6)]' 
                  : 'bg-surface-highest border-2 border-secondary/30 text-secondary'
              }`}
            >
              <Mic className={`w-10 h-10 ${isRecording ? 'text-white' : 'text-secondary'}`} />
            </button>
            <p className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Hold to Record</p>
          </div>

          <button className="flex items-center justify-center gap-2 w-full text-xs text-on-surface-variant font-bold uppercase tracking-widest hover:text-primary transition-colors">
            <RefreshCw className="w-4 h-4" />
            Generate New Phrase
          </button>
        </motion.div>
      </main>

      {/* Background Glow */}
      <div className="fixed -bottom-20 -left-20 w-80 h-80 bg-secondary/10 rounded-full blur-[100px] -z-10"></div>
    </div>
  );
}
