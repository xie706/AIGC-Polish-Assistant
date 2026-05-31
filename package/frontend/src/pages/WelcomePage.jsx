import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import { AlertCircle, ArrowRight, Shield } from 'lucide-react';

import { healthAPI } from '../api';
import { LOCAL_BUILD_LABEL, REPORT_PROCESS_NOTE } from '../version';

const LOCAL_BYPASS_CARD_KEY = 'LOCAL-ACCESS';

const WelcomePage = () => {
  const navigate = useNavigate();
  const [showWarning, setShowWarning] = useState(false);
  const [apiStatus, setApiStatus] = useState(null);

  useEffect(() => {
    const checkApiHealth = async () => {
      try {
        const response = await healthAPI.checkModels();
        setApiStatus(response.data);
      } catch (error) {
        console.error('API health check failed:', error);
      }
    };

    checkApiHealth();
  }, []);

  const handleContinue = async () => {
    if (apiStatus && apiStatus.overall_status === 'degraded') {
      const allUnavailable = Object.values(apiStatus.models || {}).every(
        (model) => model.status === 'unavailable'
      );

      if (allUnavailable) {
        toast.error('All AI models are unavailable right now.');
        return;
      }

      toast.warning('Some AI models are unavailable. Features may be limited.');
    }

    localStorage.setItem('cardKey', LOCAL_BYPASS_CARD_KEY);
    setShowWarning(true);
  };

  const handleAccept = () => {
    localStorage.setItem('cardKey', LOCAL_BYPASS_CARD_KEY);
    navigate('/workspace');
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-white to-blue-50 flex flex-col items-center justify-center p-4 sm:p-6 relative">
      <button
        onClick={() => navigate('/admin')}
        className="fixed top-6 left-6 px-4 py-2.5 bg-white/70 backdrop-blur-xl border border-white/20 shadow-lg hover:bg-white/80 text-gray-800 rounded-2xl transition-all active:scale-95 flex items-center gap-2 text-sm font-medium z-10"
      >
        <Shield className="w-4 h-4 text-blue-600" />
        Admin
      </button>

      <div className="fixed top-6 right-6 px-4 py-2.5 bg-white/75 backdrop-blur-xl border border-white/20 shadow-lg rounded-2xl text-right z-10">
        <div className="text-[12px] font-semibold text-black">{LOCAL_BUILD_LABEL}</div>
        <div className="text-[11px] text-ios-gray mt-0.5">{REPORT_PROCESS_NOTE}</div>
      </div>

      <div className="max-w-md w-full space-y-8">
        {!showWarning ? (
          <div className="bg-white/80 backdrop-blur-2xl rounded-3xl shadow-2xl border border-white/20 p-8 space-y-8 animate-fade-in-up">
            <div className="text-center space-y-4">
              <div className="inline-flex items-center justify-center w-20 h-20 bg-ios-blue rounded-[22px] shadow-lg mb-2">
                <svg className="w-10 h-10 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
              </div>
              <div>
                <h1 className="text-2xl font-bold text-black tracking-tight">AI Writing Assistant</h1>
                <p className="text-ios-gray text-sm mt-1">Local mode with login disabled</p>
              </div>
            </div>

            <button
              onClick={handleContinue}
              className="w-full bg-ios-blue hover:bg-blue-600 text-white font-semibold py-3.5 px-6 rounded-xl transition-all active:scale-95 flex items-center justify-center gap-2 text-[17px] shadow-lg hover:shadow-xl"
            >
              Continue
              <ArrowRight className="w-5 h-5" />
            </button>
          </div>
        ) : (
          <div className="bg-white/80 backdrop-blur-2xl rounded-3xl shadow-2xl border border-white/20 p-8 space-y-6 animate-scale-in">
            <div className="text-center">
              <div className="inline-flex items-center justify-center w-16 h-16 bg-ios-orange rounded-[18px] shadow-md mb-4">
                <Shield className="w-8 h-8 text-white" />
              </div>
              <h2 className="text-xl font-bold text-black tracking-tight mb-1">Academic Integrity Notice</h2>
              <p className="text-sm text-ios-gray">Please read before continuing.</p>
            </div>

            <div className="bg-gray-50 rounded-xl p-5 space-y-3 text-black text-[15px] leading-relaxed">
              <p>1. This tool is for language polishing and formatting assistance.</p>
              <p>2. You remain fully responsible for originality and final submission.</p>
              <p>3. Review all generated content before use.</p>
              <p>4. Follow your institution's AI usage policies.</p>
            </div>

            <div className="bg-red-50 rounded-xl p-4">
              <div className="flex gap-3 items-start">
                <AlertCircle className="w-5 h-5 text-ios-red flex-shrink-0 mt-0.5" />
                <p className="text-ios-red text-sm font-medium">
                  Misuse may cause academic penalties.
                </p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 pt-2">
              <button
                onClick={() => setShowWarning(false)}
                className="bg-gray-100 hover:bg-gray-200 text-black font-medium py-3.5 px-6 rounded-xl transition-all active:scale-[0.98] text-[17px]"
              >
                Back
              </button>
              <button
                onClick={handleAccept}
                className="bg-ios-green hover:bg-green-600 text-white font-semibold py-3.5 px-6 rounded-xl transition-all active:scale-[0.98] text-[17px]"
              >
                Accept
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default WelcomePage;
