import { motion } from 'motion/react';
import { XCircle, RefreshCw, HelpCircle, ArrowLeft } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

export default function PaymentFailed() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <main className="flex-1 flex flex-col items-center justify-center px-8 text-center max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          className="space-y-12 w-full"
        >
          <div className="space-y-6">
            <div className="relative w-32 h-32 mx-auto">
              <div className="absolute inset-0 bg-error-container/20 rounded-full blur-2xl"></div>
              <motion.div 
                initial={{ scale: 0 }}
                animate={{ scale: 1 }}
                className="relative w-full h-full rounded-full bg-error-container/10 border-2 border-error flex items-center justify-center text-error shadow-2xl"
              >
                <XCircle className="w-16 h-16" />
              </motion.div>
            </div>
            <div className="space-y-2">
              <h2 className="text-4xl font-headline font-bold tracking-tight">Payment Failed</h2>
              <p className="text-on-surface-variant">We couldn't verify your vocal signature.</p>
            </div>
          </div>

          <div className="glass-panel p-6 rounded-[32px] border-error/20 bg-error-container/5 space-y-4 text-left">
            <div className="flex items-start gap-4">
              <div className="w-10 h-10 rounded-xl bg-error-container/20 flex items-center justify-center text-error shrink-0">
                <XCircle className="w-5 h-5" />
              </div>
              <div>
                <h4 className="font-bold text-on-surface">Verification Mismatch</h4>
                <p className="text-sm text-on-surface-variant mt-1 leading-relaxed">
                  The vocal patterns detected did not match your stored biometric hash. This could be due to background noise or a change in tone.
                </p>
              </div>
            </div>
          </div>

          <div className="space-y-4">
            <button 
              onClick={() => navigate('/payment-command')}
              className="w-full h-16 sonic-gradient rounded-xl font-headline font-bold text-white text-lg shadow-xl shadow-primary/20 active:scale-[0.98] transition-all flex items-center justify-center gap-3"
            >
              <RefreshCw className="w-5 h-5" />
              Try Again
            </button>
            <button 
              onClick={() => navigate('/home')}
              className="w-full h-16 bg-surface-highest rounded-xl font-headline font-bold text-on-surface text-lg hover:bg-surface-high active:scale-[0.98] transition-all flex items-center justify-center gap-3"
            >
              <ArrowLeft className="w-5 h-5" />
              Back to Home
            </button>
          </div>

          <button className="flex items-center justify-center gap-2 w-full text-xs text-on-surface-variant font-bold uppercase tracking-widest hover:text-primary transition-colors">
            <HelpCircle className="w-4 h-4" />
            Contact Support
          </button>
        </motion.div>
      </main>

      {/* Background Glow */}
      <div className="fixed -bottom-20 -right-20 w-80 h-80 bg-error-container/5 rounded-full blur-[100px] -z-10"></div>
    </div>
  );
}
