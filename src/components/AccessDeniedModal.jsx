import { useEffect, useState } from "react";
import { X, ShieldAlert, Lock, AlertTriangle } from "lucide-react";
import Modal from "./Modal";

export default function AccessDeniedModal({ isOpen, onClose, accessDenied }) {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setVisible(true);
    } else {
      const timer = setTimeout(() => setVisible(false), 200);
      return () => clearTimeout(timer);
    }
  }, [isOpen]);

  if (!visible || !accessDenied) return null;

  const { message, required_permission, module, action, reason } = accessDenied;
  
  const getTitle = () => {
    if (reason === "branch_restriction") return "Branch Access Restricted";
    if (reason === "role_restriction") return "Role Access Restricted";
    if (reason === "missing_permission") return "Permission Required";
    return "Access Restricted";
  };

  const getIcon = () => {
    if (reason === "branch_restriction") return <AlertTriangle size={24} color="#f59a1f" />;
    if (reason === "role_restriction") return <Lock size={24} color="#ef4444" />;
    return <ShieldAlert size={24} color="#ef4444" />;
  };

  const getMessage = () => {
    if (reason === "branch_restriction") {
      return `You are not authorized to access this branch. Your account is assigned to a different branch.`;
    }
    if (reason === "role_restriction") {
      return `Your current role does not have permission for this action. Please contact your administrator to request access.`;
    }
    if (reason === "missing_permission") {
      return `You don't have permission to ${action?.toLowerCase() || "perform this action"} in ${module?.toLowerCase() || "this module"}. Required permission: ${required_permission}.`;
    }
    return message || "You don't have permission to perform this action.";
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={getTitle()}
      width="500px"
    >
      <div className="access-denied-content">
        <div className="access-denied-icon">
          {getIcon()}
        </div>
        
        <div className="access-denied-message">
          <p>{getMessage()}</p>
        </div>

        {required_permission && (
          <div className="access-denied-details">
            <div className="detail-row">
              <span className="detail-label">Required Permission:</span>
              <span className="detail-value">{required_permission}</span>
            </div>
          </div>
        )}

        {module && (
          <div className="access-denied-details">
            <div className="detail-row">
              <span className="detail-label">Module:</span>
              <span className="detail-value">{module}</span>
            </div>
          </div>
        )}

        {action && (
          <div className="access-denied-details">
            <div className="detail-row">
              <span className="detail-label">Action:</span>
              <span className="detail-value">{action}</span>
            </div>
          </div>
        )}

        <div className="access-denied-suggestion">
          <p>If you believe this is an error, please contact your system administrator.</p>
        </div>

        <div className="access-denied-actions">
          <button className="btn primary" onClick={onClose}>
            Understood
          </button>
        </div>
      </div>
    </Modal>
  );
}
