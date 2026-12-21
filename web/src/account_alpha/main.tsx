import { createRoot } from 'react-dom/client';
import { AccountAlpha } from './AccountAlpha';
import { accountCopy } from './messages';
import '../teaching_alpha/alpha.css';
import './account.css';

const root = document.getElementById('alpha-root');
if (!root) throw new Error('Synthetic account root is missing');
document.title = accountCopy.title;
root.dataset.bundle = 'SEBAVERSE_SYNTHETIC_ACCOUNT_ALPHA_ONLY';
createRoot(root).render(<AccountAlpha />);
