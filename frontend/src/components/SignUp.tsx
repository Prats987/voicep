import { motion } from 'motion/react';
import { ArrowLeft, ArrowRight, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

export default function SignUp() {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      {/* Header */}
      <header className="flex items-center justify-between px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <div className="flex items-center gap-4">
          <button 
            onClick={() => step === 1 ? navigate('/onboarding') : setStep(1)}
            className="text-primary hover:opacity-80 transition-opacity active:scale-95"
          >
            <ArrowLeft className="w-6 h-6" />
          </button>
          <h1 className="text-xl font-bold tracking-tighter text-primary font-headline">VoicePay</h1>
        </div>
        <div className="w-10 h-10 rounded-full flex items-center justify-center bg-surface-highest">
          <ShieldCheck className="text-on-surface-variant w-5 h-5" />
        </div>
      </header>

      <main className="flex-1 flex flex-col items-center justify-center px-6 pt-24 pb-12 relative z-10">
        <div className="w-full max-w-md space-y-12">
          {step === 1 ? (
            <motion.div 
              initial={{ opacity: 0, x: 20 }}
              animate={{ opacity: 1, x: 0 }}
              className="space-y-12"
            >
              <div className="space-y-3">
                <h2 className="text-4xl font-headline font-bold tracking-tight leading-tight">
                  Welcome to <span className="text-primary">VoicePay</span>
                </h2>
                <p className="text-on-surface-variant text-lg">
                  Enter your phone number to get started
                </p>
              </div>

              <div className="space-y-8">
                <div className="relative group">
                  <label className="block text-xs font-medium text-on-surface-variant uppercase tracking-widest mb-3 ml-1">
                    Phone Number
                  </label>
                  <div className="flex items-center bg-surface-lowest rounded-xl border border-transparent focus-within:border-primary/30 transition-all duration-300 shadow-inner">
                    <div className="flex items-center px-4 border-r border-outline-variant/20 h-14">
                      <span className="text-on-surface font-medium">+91</span>
                    </div>
                    <input 
                      type="tel" 
                      className="w-full bg-transparent border-none focus:ring-0 text-xl tracking-widest h-14 px-4 text-on-surface placeholder:text-on-surface-variant/30"
                      placeholder="00000 00000"
                    />
                  </div>
                </div>

                <div className="glass-panel p-5 rounded-2xl flex items-start gap-4">
                  <div className="w-12 h-12 rounded-xl sonic-gradient flex items-center justify-center shrink-0 shadow-lg">
                    <ShieldCheck className="text-white w-6 h-6" />
                  </div>
                  <div>
                    <h4 className="font-headline font-medium text-on-surface">Voice Authentication</h4>
                    <p className="text-sm text-on-surface-variant mt-1">Your identity is your voice. No more complex passwords.</p>
                  </div>
                </div>
              </div>

              <button 
                onClick={() => setStep(2)}
                className="w-full h-16 sonic-gradient rounded-xl font-headline font-bold text-white text-lg flex items-center justify-center gap-2 shadow-xl shadow-primary/25 active:scale-[0.98] transition-all"
              >
                Continue
                <ArrowRight className="w-5 h-5" />
              </button>
            </motion.div>
          ) : (
            <motion.div 
              initial={{ opacity: 0, x: 20 }}
              animate={{ opacity: 1, x: 0 }}
              className="space-y-12"
            >
              <div className="space-y-3">
                <h2 className="text-4xl font-headline font-bold tracking-tight leading-tight">
                  Verify Phone
                </h2>
                <p className="text-on-surface-variant text-lg">
                  We've sent a 6-digit code to <span className="text-primary">+91 98765 43210</span>
                </p>
              </div>

              <div className="flex justify-between gap-2">
                {[1, 2, 3, 4, 5, 6].map((i) => (
                  <input 
                    key={i}
                    type="text"
                    maxLength={1}
                    className="w-full aspect-square text-center text-2xl font-headline font-bold bg-surface-lowest border-none rounded-xl text-primary ring-1 ring-white/10 focus:ring-2 focus:ring-primary transition-all"
                    placeholder="•"
                  />
                ))}
              </div>

              <div className="space-y-6">
                <button 
                  onClick={() => navigate('/consent')}
                  className="w-full h-16 sonic-gradient rounded-xl font-headline font-bold text-white text-lg flex items-center justify-center gap-2 shadow-xl active:scale-[0.98] transition-all"
                >
                  Verify & Continue
                </button>
                <div className="text-center">
                  <button className="text-sm text-on-surface-variant hover:text-primary transition-colors">
                    Didn't receive code? <span className="text-primary font-bold">Resend</span>
                  </button>
                </div>
              </div>
            </motion.div>
          )}
        </div>
      </main>

      {/* Decorative Elements */}
      <div className="fixed bottom-0 right-0 w-full h-1/2 opacity-10 pointer-events-none -z-10 overflow-hidden">
        <div className="absolute top-1/4 -right-20 w-64 h-64 bg-primary/20 rounded-full blur-[100px]"></div>
        <div className="absolute bottom-1/4 -left-20 w-80 h-80 bg-secondary/20 rounded-full blur-[120px]"></div>
      </div>
    </div>
  );
}
