import { Navigate, useSearchParams } from 'react-router';

/** Old links to the former engine page keep working. */
export function ApexRedirect() {
  const [params] = useSearchParams();
  const tab = params.get('tab');
  if (tab === 'builder') return <Navigate to="/strategies?tab=describe" replace />;
  return <Navigate to={tab === 'radar' ? '/signals?tab=radar' : tab === 'dna' ? '/signals?tab=settings' : '/signals'} replace />;
}
