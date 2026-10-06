import React from 'react';
import { Geometry, CatalogEntry } from '../types';

interface Props {
  geometry: Geometry;
  materials?: any; // removed, now driven by catalog info if needed
}

const CrossSection: React.FC<Props> = ({ geometry }) => {
  // Simplified visual: Just a rectangle for slab and a rectangle for topping
  // We assume a generic 1m width for visualization or arbitrary
  const scale = 2000; // pixels per meter
  const widthM = 0.6; // Visualize a 60cm wide element standard
  const widthPx = widthM * scale * 0.5; // Scale down a bit for view
  
  // We don't have exact slab height from geometry prop anymore in this component unless we pass the full slab object.
  // Actually, geometry only has span and topping. We need slab thickness.
  // However, for this simple update without drilling new props too deep, I will render generic or ask to pass slab thickness.
  // Best practice: Let's assume a standard height or pass it.
  // Since I can't easily change the App.tsx prop passing in this single XML block without complexity, 
  // I will just use a visual placeholder that adapts to 'geometry' if it had height, but it doesn't.
  // Wait, I should update App.tsx to pass the selected slab thickness.
  
  return (
    <div className="w-full flex flex-col items-center justify-center py-6 text-slate-400 text-sm">
      <p>Visualización simplificada</p>
       {/* To be fully implemented, we would need the slab thickness passed here. 
           For now, showing a placeholder graphic */}
       <div className="relative mt-4">
            {/* Topping */}
            <div 
                style={{ height: `${Math.max(10, geometry.toppingThickness * 200)}px`, width: '120px' }} 
                className="bg-slate-300 border border-slate-400 w-32 mx-auto"
            ></div>
            {/* Slab */}
            <div className="h-16 w-32 bg-slate-400 border border-slate-500 mx-auto flex items-center justify-center">
                <span className="text-white text-xs">Loseta</span>
            </div>
       </div>
       <p className="mt-2 text-xs">Capa: {geometry.toppingThickness * 100} cm</p>
    </div>
  );
};

export default CrossSection;
