"""Physical geometry measurements on research masks. Not clinical tooth dimensions."""
import numpy as np
def region_measurements(instances,source):
    spacing=np.array(source.GetSpacing(),float)
    if instances.shape!=source.GetSize()[::-1] or np.any(spacing<=0):
        raise ValueError('Invalid geometry')
    result={}
    for n in np.unique(instances):
        if not n:continue
        p=np.argwhere(instances==n); lo=p.min(0);hi=p.max(0)
        # Bounding box along image axes, not tooth longitudinal axis.
        extent=(hi-lo+1)[::-1]*spacing
        center=p.mean(0);target=p[np.argmin(np.sum((p-center)**2,axis=1))]
        result[int(n)]={'volume_mm3':round(float(len(p)*spacing.prod()),3),
            'bbox_xyz_mm':[round(float(v),3) for v in extent],
            'touches_roi_boundary':bool(np.any(lo==0) or np.any(hi==np.array(instances.shape)-1)),
            'target_zyx':target.tolist(),'centroid_lps_mm':list(source.TransformContinuousIndexToPhysicalPoint(tuple(float(v) for v in center[::-1])))}
    return result
def points_lps(zyx,geometry):
    p=np.asarray(zyx,dtype=float);size=np.asarray(geometry['size_xyz'])[::-1]
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all() or np.any(p<0) or np.any(p>=size) or not np.equal(p,np.floor(p)).all():raise ValueError('Invalid point')
    return (p[:,::-1]*np.asarray(geometry['spacing_mm']))@np.asarray(geometry['direction']).reshape(3,3).T+geometry['origin']
def measure(zyx,geometry):
    p=points_lps(zyx,geometry)
    if len(p)==2:return float(np.linalg.norm(p[1]-p[0]))
    if len(p)==3:
        a,b=p[0]-p[1],p[2]-p[1];norm=np.linalg.norm(a)*np.linalg.norm(b)
        if norm==0:raise ValueError('Undefined angle')
        return float(np.degrees(np.arccos(np.clip(np.dot(a,b)/norm,-1,1))))
    raise ValueError('Two or three points required')
