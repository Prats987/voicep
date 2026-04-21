import { motion } from 'motion/react';
import { ArrowLeft, ChevronRight, Eye, Fingerprint, Mic } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

export default function Login() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center justify-between px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <div className="flex items-center gap-4">
          <button 
            onClick={() => navigate('/signup')}
            className="text-primary hover:opacity-80 transition-opacity active:scale-95"
          >
            <ArrowLeft className="w-6 h-6" />
          </button>
          <h1 className="text-xl font-bold tracking-tighter text-primary font-headline">VoicePay</h1>
        </div>
      </header>

      <main className="flex-1 flex flex-col items-center justify-center px-6 pt-24 pb-12 relative z-10">
        <div className="w-full max-w-md space-y-12">
          <div className="space-y-4">
            <h2 className="text-4xl font-headline font-bold tracking-tight leading-tight">
              Enter Password
            </h2>
            <p className="text-on-surface-variant text-lg">
              Please enter your account password for <span className="text-primary font-medium">+91 98765 43210</span>
            </p>
          </div>

          <div className="space-y-8">
            <div className="space-y-2">
              <label className="text-xs uppercase tracking-widest font-bold text-on-surface-variant ml-1">
                Security Credentials
              </label>
              <div className="relative group">
                <input 
                  type="password" 
                  className="w-full h-16 bg-surface-lowest border-none rounded-xl px-6 text-xl text-primary placeholder:text-on-surface-variant/20 focus:ring-2 focus:ring-primary/30 transition-all outline-none"
                  placeholder="••••••••"
                />
                <div className="absolute right-6 top-1/2 -translate-y-1/2">
                  <button className="text-on-surface-variant hover:text-primary transition-colors">
                    <Eye className="w-5 h-5" />
                  </button>
                </div>
              </div>
            </div>

            <div className="flex flex-col gap-4">
              <button 
                onClick={() => navigate('/home')}
                className="sonic-gradient h-16 w-full rounded-xl flex items-center justify-center gap-3 text-white font-bold text-lg hover:shadow-lg transition-all active:scale-[0.98]"
              >
                Sign In
                <ChevronRight className="w-5 h-5" />
              </button>
              <div className="flex justify-between items-center px-1">
                <button className="text-on-surface-variant hover:text-primary transition-colors text-sm font-medium">
                  Forgot Password?
                </button>
                <div className="flex items-center gap-2 text-on-surface-variant/40">
                  <span className="w-1.5 h-1.5 rounded-full bg-primary/40"></span>
                  <span className="text-[10px] uppercase tracking-tighter font-bold">Encrypted Node 04</span>
                </div>
              </div>
            </div>
          </div>

          <div className="pt-12">
            <div className="h-[1px] bg-surface-highest w-full mb-8"></div>
            <div className="grid grid-cols-2 gap-4">
              <div className="bg-surface-lowest p-6 rounded-xl space-y-4 hover:bg-surface-highest transition-colors cursor-pointer group border border-white/5">
                <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center text-primary group-hover:scale-110 transition-transform">
                  <Mic className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-xs font-bold text-on-surface-variant uppercase tracking-widest">Sonic ID</p>
                  <p className="text-on-surface font-medium">Voice Login</p>
                </div>
              </div>
              <div className="bg-surface-lowest p-6 rounded-xl space-y-4 hover:bg-surface-highest transition-colors cursor-pointer group border border-white/5">
                <div className="w-10 h-10 rounded-full bg-secondary/10 flex items-center justify-center text-secondary group-hover:scale-110 transition-transform">
                  <Fingerprint className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-xs font-bold text-on-surface-variant uppercase tracking-widest">Biometric</p>
                  <p className="text-on-surface font-medium">Touch ID</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </main>

      {/* Decorative Waveform */}
      <div className="fixed bottom-0 left-0 w-full h-24 overflow-hidden pointer-events-none opacity-20">
        <div className="absolute bottom-0 w-full flex items-end justify-center gap-1.5 h-12">
          {[4, 8, 12, 6, 10, 4, 8, 12, 6, 10, 4, 8, 12, 6, 10, 4].map((h, i) => (
            <div key={i} className={`w-1 rounded-full ${i % 3 === 0 ? 'bg-primary' : i % 3 === 1 ? 'bg-secondary' : 'bg-tertiary'}`} style={{ height: `${h * 4}px` }} />
          ))}
        </div>
      </div>
    </div>
  );
}
