import { motion } from 'motion/react';
import { ArrowLeft, Bell, ChevronRight, Download, History, Info, Lock, LogOut, Mic, Shield, Trash2, User } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

export default function Settings() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-background text-on-surface pb-32">
      <header className="fixed top-0 w-full z-50 flex justify-between items-center px-6 py-4 bg-background/80 backdrop-blur-md">
        <div className="flex items-center gap-4">
          <button 
            onClick={() => navigate('/home')}
            className="text-primary hover:opacity-80 transition-opacity active:scale-95"
          >
            <ArrowLeft className="w-6 h-6" />
          </button>
          <h1 className="text-xl font-bold tracking-tighter text-on-surface font-headline">Settings</h1>
        </div>
      </header>

      <main className="pt-24 px-6 max-w-2xl mx-auto space-y-8">
        {/* Profile Section */}
        <section className="glass-panel rounded-3xl p-8 flex flex-col md:flex-row items-center gap-6 relative overflow-hidden">
          <div className="absolute -right-10 -top-10 w-40 h-40 bg-primary/20 rounded-full blur-[60px]"></div>
          <div className="w-24 h-24 rounded-2xl bg-gradient-to-br from-primary to-secondary flex items-center justify-center text-white text-3xl font-bold font-headline shadow-lg">
            AS
          </div>
          <div className="text-center md:text-left flex-1">
            <h2 className="text-3xl font-headline font-bold text-on-surface tracking-tight">Alex Sterling</h2>
            <p className="text-on-surface-variant font-medium">alex.sterling@voicepay.eth</p>
            <div className="mt-4 flex flex-wrap justify-center md:justify-start gap-2">
              <span className="inline-flex items-center gap-2 px-3 py-1 bg-primary/10 text-primary border border-primary/20 rounded-full text-xs font-semibold uppercase tracking-widest">
                <Shield className="w-3 h-3" />
                Voice Enrolled
              </span>
              <span className="inline-flex items-center gap-2 px-3 py-1 bg-surface-highest text-on-surface-variant rounded-full text-xs font-semibold uppercase tracking-widest">
                Level 3 Security
              </span>
            </div>
          </div>
        </section>

        {/* Settings Groups */}
        <div className="space-y-8">
          {/* Voice & Security */}
          <section className="space-y-4">
            <h3 className="font-headline text-sm font-bold tracking-widest text-primary uppercase px-1">Voice & Security</h3>
            <div className="space-y-2">
              <SettingsItem icon={Mic} label="Re-enroll Voice Model" />
              <SettingsItem icon={Lock} label="Security Gates" />
              <SettingsItem icon={Shield} label="Biometric Settings" />
            </div>
          </section>

          {/* Privacy & Data */}
          <section className="space-y-4">
            <h3 className="font-headline text-sm font-bold tracking-widest text-primary uppercase px-1">Privacy & Data</h3>
            <div className="space-y-2">
              <SettingsItem icon={History} label="Consent Log" />
              <SettingsItem icon={Download} label="Download Personal Data" />
              <SettingsItem 
                icon={Trash2} 
                label="Delete All Account Data" 
                destructive 
                onClick={() => navigate('/delete-confirmation')}
              />
            </div>
          </section>

          {/* App Settings */}
          <section className="space-y-4">
            <h3 className="font-headline text-sm font-bold tracking-widest text-primary uppercase px-1">Application</h3>
            <div className="space-y-2">
              <div className="group bg-surface-low hover:bg-surface-high p-5 rounded-2xl flex items-center justify-between transition-all cursor-pointer">
                <div className="flex items-center gap-4">
                  <div className="w-10 h-10 rounded-xl bg-surface-highest flex items-center justify-center text-on-surface-variant">
                    <Bell className="w-5 h-5" />
                  </div>
                  <span className="font-medium text-on-surface">Global Notifications</span>
                </div>
                <div className="w-10 h-6 bg-primary rounded-full relative flex items-center px-1">
                  <div className="w-4 h-4 bg-white rounded-full ml-auto"></div>
                </div>
              </div>
              <SettingsItem icon={Info} label="About VoicePay" />
            </div>
          </section>
        </div>

        {/* Sign Out */}
        <div className="py-12 flex flex-col items-center gap-4">
          <button 
            onClick={() => navigate('/')}
            className="px-8 py-3 bg-surface-highest hover:bg-surface-high text-on-surface font-headline font-bold rounded-xl transition-all hover:scale-105 active:scale-95 flex items-center gap-2"
          >
            <LogOut className="w-5 h-5" />
            Sign Out
          </button>
          <p className="text-on-surface-variant text-xs opacity-50">App Version 2.4.0-build.882</p>
        </div>
      </main>
    </div>
  );
}

function SettingsItem({ icon: Icon, label, destructive, onClick }: { icon: any, label: string, destructive?: boolean, onClick?: () => void }) {
  return (
    <div 
      onClick={onClick}
      className={`group ${destructive ? 'bg-error-container/10 hover:bg-error-container/20' : 'bg-surface-low hover:bg-surface-high'} p-5 rounded-2xl flex items-center justify-between transition-all cursor-pointer`}
    >
      <div className="flex items-center gap-4">
        <div className={`w-10 h-10 rounded-xl ${destructive ? 'bg-error-container/20 text-error' : 'bg-surface-highest text-on-surface-variant group-hover:text-primary'} flex items-center justify-center transition-colors`}>
          <Icon className="w-5 h-5" />
        </div>
        <span className={`font-medium ${destructive ? 'text-error font-bold' : 'text-on-surface'}`}>{label}</span>
      </div>
      <ChevronRight className={`w-5 h-5 ${destructive ? 'text-error' : 'text-on-surface-variant'}`} />
    </div>
  );
}
