import { createRoot } from 'react-dom/client';
import { TeachingAlpha } from './TeachingAlpha';
import { copy } from './messages';
import './alpha.css';

const root = document.getElementById('alpha-root');
if (!root) throw new Error('Local teaching alpha root is missing');
document.title = copy.pageTitle;
root.dataset.bundle = 'SEBAVERSE_LOCAL_TEACHING_ALPHA_ONLY';
createRoot(root).render(<TeachingAlpha />);
