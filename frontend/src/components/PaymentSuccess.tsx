import { motion } from 'motion/react';
import { CheckCircle2, Share2, Download, ExternalLink, ArrowRight } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useRef } from 'react';
import { getFlowState } from '../lib/flowStore';
import jsPDF from 'jspdf';
import html2canvas from 'html2canvas';

export default function PaymentSuccess() {
  const navigate = useNavigate();
  const flow = getFlowState();
  const result = flow.paymentResult;
  const receiptRef = useRef<HTMLDivElement>(null);

  const amount = result?.amount || 1200;
  const recipient = result?.recipient || 'Sarah Miller';
  const txRef = result?.txRef || 'TX_MOCK_001';
  const voiceHash = result?.voiceHash || '0x7a2f...92e1';
  const date = new Date().toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });

  // ── Receipt: download as PDF ─────────────────────────────────────────────
  const handleReceipt = async () => {
    if (!receiptRef.current) return;

    const canvas = await html2canvas(receiptRef.current, {
      backgroundColor: '#0f0f1a',
      scale: 2,
      useCORS: true,
    });

    const imgData = canvas.toDataURL('image/png');
    const pdf = new jsPDF({
      orientation: 'portrait',
      unit: 'px',
      format: [canvas.width / 2, canvas.height / 2],
    });

    pdf.addImage(imgData, 'PNG', 0, 0, canvas.width / 2, canvas.height / 2);
    pdf.save(`VoicePay_Receipt_${txRef}.pdf`);
  };

  // ── Share: share as image via Web Share API ──────────────────────────────
  const handleShare = async () => {
    if (!receiptRef.current) return;

    const canvas = await html2canvas(receiptRef.current, {
      backgroundColor: '#0f0f1a',
      scale: 2,
      useCORS: true,
    });

    canvas.toBlob(async (blob) => {
      if (!blob) return;

      const file = new File([blob], `VoicePay_${txRef}.png`, { type: 'image/png' });

      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({
          title: 'VoicePay Receipt',
          text: `I sent ₹${amount.toFixed(2)} to ${recipient} via VoicePay. Ref: ${txRef}`,
          files: [file],
        });
      } else {
        // Fallback: download the image if Web Share API not supported
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `VoicePay_${txRef}.png`;
        a.click();
        URL.revokeObjectURL(url);
      }
    }, 'image/png');
  };

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <main className="flex-1 flex flex-col items-center justify-center px-8 text-center max-w-md mx-auto w-full">
        <motion.div
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          className="space-y-12 w-full"
        >
          {/* ── This ref wraps everything that gets captured ── */}
          <div ref={receiptRef} className="space-y-12 w-full bg-background p-4 rounded-3xl">

            <div className="space-y-6">
              <div className="relative w-32 h-32 mx-auto">
                <div className="absolute inset-0 bg-primary/20 rounded-full blur-2xl"></div>
                <motion.div
                  initial={{ scale: 0 }}
                  animate={{ scale: 1 }}
                  transition={{ type: 'spring', stiffness: 200, damping: 15 }}
                  className="relative w-full h-full rounded-full bg-primary/10 border-2 border-primary flex items-center justify-center text-primary shadow-2xl"
                >
                  <CheckCircle2 className="w-16 h-16" />
                </motion.div>
              </div>
              <div className="space-y-2">
                <h2 className="text-4xl font-headline font-bold tracking-tight">Payment Successful</h2>
                <p className="text-on-surface-variant">Your transaction has been finalized and recorded.</p>
              </div>
            </div>

            <div className="text-center">
              <h3 className="text-5xl font-headline font-bold tracking-tight text-primary">
                ₹ {amount.toFixed(2)}
              </h3>
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-on-surface-variant mt-2">
                Sent to {recipient}
              </p>
            </div>

            <div className="glass-panel p-6 rounded-[32px] border-white/5 space-y-4 text-left">
              <div className="flex justify-between items-center">
                <span className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Transaction ID</span>
                <span className="text-[10px] font-mono text-primary">{txRef}</span>
              </div>
              <div className="h-[1px] bg-white/5 w-full"></div>
              <div className="flex justify-between items-center">
                <span className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Blockchain Hash</span>
                <span className="text-[10px] font-mono text-secondary">{voiceHash}</span>
              </div>
              <div className="h-[1px] bg-white/5 w-full"></div>
              <div className="flex justify-between items-center">
                <span className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Date</span>
                <span className="text-[10px] font-mono text-on-surface">{date}</span>
              </div>
              <div className="h-[1px] bg-white/5 w-full"></div>
              <div className="flex justify-between items-center">
                <span className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Powered by</span>
                <span className="text-[10px] font-mono text-primary">VoicePay</span>
              </div>
            </div>

          </div>
          {/* ── End of captured region ── */}

          <div className="grid grid-cols-2 gap-4">
            <button
              onClick={handleShare}
              className="h-14 bg-surface-highest rounded-xl flex items-center justify-center gap-2 text-on-surface font-bold text-sm hover:bg-surface-high transition-all active:scale-95"
            >
              <Share2 className="w-4 h-4" />
              Share
            </button>
            <button
              onClick={handleReceipt}
              className="h-14 bg-surface-highest rounded-xl flex items-center justify-center gap-2 text-on-surface font-bold text-sm hover:bg-surface-high transition-all active:scale-95"
            >
              <Download className="w-4 h-4" />
              Receipt
            </button>
          </div>

          <button
            onClick={() => navigate('/home')}
            className="w-full h-16 sonic-gradient rounded-xl font-headline font-bold text-white text-lg shadow-xl shadow-primary/20 active:scale-[0.98] transition-all flex items-center justify-center gap-3"
          >
            Back to Home
            <ArrowRight className="w-5 h-5" />
          </button>
        </motion.div>
      </main>

      {[...Array(12)].map((_, i) => (
        <motion.div
          key={i}
          initial={{ y: 0, opacity: 0 }}
          animate={{
            y: [0, -100, 100],
            opacity: [0, 1, 0],
            x: (Math.random() - 0.5) * 200,
          }}
          transition={{
            duration: 2,
            repeat: Infinity,
            delay: Math.random() * 2,
          }}
          className="absolute w-1.5 h-1.5 bg-primary rounded-full blur-[0.5px]"
          style={{
            bottom: '20%',
            left: `${Math.random() * 100}%`,
          }}
        />
      ))}
    </div>
  );
}