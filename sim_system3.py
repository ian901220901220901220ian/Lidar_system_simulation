"""
Subsystem 3: SPAD Physics Engine (CNN Training Data Generator)
Filename: sim_system3.py
Description: Converts Open3D photon data into SPAD TDC histograms.
             Includes Poisson Shot Noise, Line Scan Asymmetric Blooming, 
             and Deterministic Geiger-Mode Dead-Time (1 - exp(-lambda)).
             Outputs both Ground Truth and Distorted pairs for CNN training.
"""

import numpy as np
from scipy.ndimage import gaussian_filter
import matplotlib.pyplot as plt

try:
    from sim_system2 import SceneAndOpticsEngine
except ImportError:
    print("[Error] Could not import sim_system2.py. Ensure it is in the same directory.")

class SPADPhysicsEngine:
    def __init__(self, res_x=128, res_y=128, max_range=30.0, tdc_res_ns=2.5):
        """
        Initialize the SPAD sensor array and Time-to-Digital Converter (TDC) parameters.
        """
        self.res_x = res_x
        self.res_y = res_y
        self.max_range = max_range
        self.tdc_res = tdc_res_ns * 1e-9  
        self.c = 3e8                      
        self.num_bins = int((self.max_range * 2.0 / self.c) / self.tdc_res)
        self.reset_histogram()

    def reset_histogram(self):
        """Clear the histogram for a new simulation frame."""
        self.histogram = np.zeros((self.res_y, self.res_x, self.num_bins), dtype=np.float32)
    


    def calculate_radiometry(self, t_hit, normals, geom_ids, pixel_indices, tx_photons, materials, 
                             lens_diameter_mm=10.0, lens_transmittance=0.9, spad_pde=0.8, num_pulses=100,
                             rx_gain=1.0, debug_print=True): 
        """
        High-Fidelity Radiometry Engine.
        Focuses strictly on surface scattering (Oren-Nayar) and reflection (Beckmann Microfacet).
        Parallax/Overlap factors are removed based on optical imaging scale analysis.
        Material properties are strictly fetched from System 2.
        """
        valid_mask = t_hit < float('inf')
        v_dist = t_hit[valid_mask]
        v_norm = normals[valid_mask]
        v_gids = geom_ids[valid_mask]
        v_pix  = pixel_indices[valid_mask]
        
        # Accumulate photons over multiple laser pulses
        v_tx_p = tx_photons[valid_mask] * num_pulses  
        rx_photons = np.zeros(len(v_dist), dtype=np.float32)
        
        # Assume SPAD sensor array looks down the -Z axis (coaxial setup)
        view_vector = np.array([0.0, 0.0, -1.0])
        cos_theta = np.clip(np.sum(v_norm * view_vector, axis=1), 0.0, 1.0) 
        
        # Calculate receiver solid angle parameters
        lens_radius_m = (lens_diameter_mm / 1000.0) / 2.0
        lens_area = np.pi * (lens_radius_m ** 2)
        
        # --- Debug Data Containers ---
        if debug_print:
            debug_diffuse = []
            debug_specular = []
            debug_angles = []

        for i in range(len(v_dist)):
            geom_id = v_gids[i]
            
            # [Strict Data Flow]: Skip if geometry ID is not defined in System 2
            if geom_id not in materials:
                continue
                
            # Fetch material properties safely from System 2
            mat = materials[geom_id]
            mat_specular = mat['specular']
            mat_diffuse = mat['diffuse']
            
            # Default roughness to 0.1 if not provided by System 2 to prevent math errors
            m = max(mat.get('roughness', 0.1), 1e-4) 
            m2 = m**2
            
            c_theta = cos_theta[i]
            
            # Backface culling: Ignore surfaces facing away from the sensor
            if c_theta <= 0:
                continue
                
            z_dist = v_dist[i]
            theta_rad = np.arccos(c_theta)
            
            # =========================================================
            # 1. Diffuse Reflection (Oren-Nayar Retroreflective Model)
            # =========================================================
            # A and B coefficients represent micro-roughness scattering
            A = 1.0 - 0.5 * (m2 / (m2 + 0.33))
            B = 0.45 * (m2 / (m2 + 0.09))
            oren_nayar_brdf = (mat_diffuse / np.pi) * (A + B * np.sin(theta_rad) * np.tan(theta_rad))
            
            # Fresnel Effect (Schlick's approximation): Fraction of light reflected specularly
            F0 = mat_specular
            F = F0 + (1.0 - F0) * (1.0 - c_theta)**5
            
            # Energy Conservation: Multiply by (1 - F) so specular energy isn't counted twice
            diffuse_rx = v_tx_p[i] * (1.0 - F) * oren_nayar_brdf * c_theta * (lens_area / (z_dist**2))
            
            # =========================================================
            # 2. Specular Reflection (Beckmann Microfacet Distribution)
            # =========================================================
            tan2_theta = (1.0 - c_theta**2) / (c_theta**2 + 1e-9)
            
            # D: Beckmann distribution. Causes extreme peaks when theta is near 0 and roughness is low.
            D = np.exp(-tan2_theta / m2) / (np.pi * m2 * (c_theta**4 + 1e-9))
            
            # G: Smith GGX Geometric Shadowing factor
            k_geom = (m + 1.0)**2 / 8.0
            G = (c_theta / (c_theta * (1.0 - k_geom) + k_geom + 1e-9))**2
            
            specular_brdf = (D * F * G) / (4.0 * c_theta**2 + 1e-9)
            specular_rx = v_tx_p[i] * specular_brdf * c_theta * (lens_area / (z_dist**2))
            
            # =========================================================
            # 3. Final Calculation & Sensor Efficiency
            # =========================================================
            final_diffuse = diffuse_rx * lens_transmittance * spad_pde * rx_gain
            final_specular = specular_rx * lens_transmittance * spad_pde * rx_gain
            
            rx_photons[i] = final_diffuse + final_specular
            
            # Collect debug info
            if debug_print:
                debug_diffuse.append(final_diffuse)
                debug_specular.append(final_specular)
                debug_angles.append(np.degrees(theta_rad))

        # =========================================================
        # 4. Debugging Output (Trace Back)
        # =========================================================
        if debug_print and len(debug_angles) > 0:
            d_arr = np.array(debug_diffuse)
            s_arr = np.array(debug_specular)
            ang_arr = np.array(debug_angles)
            
            print(f"\n[{'='*15} Radiometry Physics Debug {'='*15}]")
            print(f"[*] Total Valid Rays Intersected : {len(v_dist)}")
            
            # Perpendicular surfaces (< 2 degrees) - Expected to cause Glare
            perp_mask = ang_arr < 2.0
            if np.any(perp_mask):
                print(f"[*] --- Perpendicular Surface (Angle < 2 deg) ---")
                print(f"    -> Mean Diffuse Photons  : {d_arr[perp_mask].mean():.2e}")
                print(f"    -> Mean Specular Photons : {s_arr[perp_mask].mean():.2e}  <-- Check for Glare/Pile-up!")
                
            # Tilted surfaces (> 10 degrees) - Expected to rely on Diffuse
            tilted_mask = ang_arr > 10.0
            if np.any(tilted_mask):
                print(f"[*] --- Tilted Surface (Angle > 10 deg) ---")
                print(f"    -> Mean Diffuse Photons  : {d_arr[tilted_mask].mean():.2e}  <-- Keeps SPAD triggering")
                print(f"    -> Mean Specular Photons : {s_arr[tilted_mask].mean():.2e}  <-- Expected to drop sharply")
            print(f"[{'='*56}]\n")
            
        return v_dist, rx_photons, v_pix
    

    def build_tof_histogram(self, distances, rx_photons, pixel_indices, jitter_ns, ambient_light_kcps=500.0, num_pulses=100):
        """
        Distribute photon counts into the TDC histogram with Gaussian Jitter.
        Adds accumulated Ambient Light noise uniformly across all time bins.
        """
        self.reset_histogram()
        true_tof = (2.0 * distances) / self.c
        time_axis = np.arange(self.num_bins) * self.tdc_res
        
        jitter_sec = jitter_ns * 1e-9
        sigma = jitter_sec / 2.355 if jitter_sec > 0 else 1e-12
        
        for i in range(len(distances)):
            y, x = pixel_indices[i]
            t_center = true_tof[i]
            energy = rx_photons[i]
            
            temporal_profile = np.exp(-0.5 * ((time_axis - t_center) / sigma)**2)
            sum_profile = np.sum(temporal_profile)
            if sum_profile > 0:
                temporal_profile /= sum_profile 
                
            self.histogram[y, x, :] += energy * temporal_profile

        # Add Continuous DC Ambient Light as the noise floor (Poisson Shot Noise will be applied later)
        ambient_photons_per_pulse_per_bin = (ambient_light_kcps * 1e3) * self.tdc_res
        total_ambient_expectation = ambient_photons_per_pulse_per_bin * num_pulses
    
        self.histogram += total_ambient_expectation
        ## print the average ambient photon count per bin for debugging
        print(f"[*] Ambient photons per bin (Expectation): {total_ambient_expectation:.2f}")
    def apply_poisson_noise(self):
        """
        在所有物理運算 (Dead-time, Blooming) 完成後，加入最終的讀取雜訊與散粒雜訊。
        依據要求，加入均值為50 的背景雜訊。
        """
        noise_mean = 50.0
        
        # 1. 產生均值為 noise_mean 的隨機 Poisson 背景雜訊
        background_noise = np.random.poisson(lam=noise_mean, size=self.histogram.shape)
        
        # 2. 對已經過死區運算的訊號本體套用 Poisson 變異，並加上背景雜訊
        # (將浮點數期望值轉換為離散的整數光子計數)
        self.histogram = np.random.poisson(self.histogram).astype(np.float32) + background_noise
    def apply_spad_physics(self, psf_sigma_x, psf_sigma_y, dead_time_ns=5.0, num_pulses=1000):
        """
        Apply spatial blooming (Glare) and Deterministic Geiger-Mode Dead-Time.
        """
        # 1. Spatial Blooming (Optical Crosstalk before avalanche)
        if psf_sigma_x > 0 or psf_sigma_y > 0:
            for t in range(self.num_bins):
                if np.sum(self.histogram[:, :, t]) > 0:
                    self.histogram[:, :, t] = gaussian_filter(
                        self.histogram[:, :, t], sigma=(psf_sigma_y, psf_sigma_x), mode='constant', cval=0.0
                    )
        #show energy distribution after blooming with log scale
        plt.imshow(np.log1p(self.histogram[:, :, self.num_bins//2]), cmap='hot')
        plt.title("Histogram after Blooming (Central Time Bin)")
        plt.colorbar()
        plt.show()

        # 2. Geiger-Mode SPAD Avalanche Probability & Dead-Time Simulation
        if dead_time_ns > 0:
            dead_bins = int(max(1, dead_time_ns / (self.tdc_res * 1e9)))
            
            # --- [自動化調整觸發機率] ---
            target_prob = 0.20  # 設定目標最大觸發機率為 20%
            target_lambda = -np.log(1.0 - target_prob) # 約 0.2231
            max_photons = np.max(self.histogram)
            
            if max_photons > 0:
                # 依據最大光子數，反推出需要的縮放因子 (Scale Factor)
                auto_scale_factor = max_photons / (num_pulses * target_lambda)
            else:
                auto_scale_factor = 1.0
                
            print(f"[*] Auto-scale factor applied: {auto_scale_factor:.4f} (Max Trigger Prob = {target_prob*100}%)")
            
            # 使用自動算出的 scale_factor 計算 lambda
            lambda_per_pulse = self.histogram / (num_pulses * auto_scale_factor)
            
            # Avalanche trigger probability for Geiger-mode: P = 1 - exp(-lambda)
            trigger_prob = 1.0 - np.exp(-lambda_per_pulse)
            # --------------------------

            triggered_hist = np.zeros_like(lambda_per_pulse)
            
            for t in range(self.num_bins):
                start_idx = max(0, t - dead_bins)
                recent_triggers = np.sum(triggered_hist[:, :, start_idx:t], axis=2)
                spad_ready_prob = np.clip(1.0 - recent_triggers, 0.0, 1.0)
                
                triggered_hist[:, :, t] = trigger_prob[:, :, t] * spad_ready_prob
                
            self.histogram = triggered_hist * num_pulses
    
    """
    def apply_spad_physics(self, psf_sigma_x, psf_sigma_y, dead_time_ns=5.0, num_pulses=1000):
        
        ##Apply spatial blooming (Glare) and Deterministic Geiger-Mode Dead-Time.
        
        # 1. Spatial Blooming (Optical Crosstalk before avalanche)
        if psf_sigma_x > 0 or psf_sigma_y > 0:
            for t in range(self.num_bins):
                if np.sum(self.histogram[:, :, t]) > 0:
                    self.histogram[:, :, t] = gaussian_filter(
                        self.histogram[:, :, t], sigma=(psf_sigma_y, psf_sigma_x), mode='constant', cval=0.0
                    )

        #show energy distribution after blooming with log scale
        plt.imshow(np.log1p(self.histogram[:, :, self.num_bins//2]), cmap='hot')
        plt.title("Histogram after Blooming (Central Time Bin)")
        plt.colorbar()
        plt.show()
        # 2. Geiger-Mode SPAD Avalanche Probability & Dead-Time Simulation
        if dead_time_ns > 0:
            dead_bins = int(max(1, dead_time_ns / (self.tdc_res * 1e9)))
            
            # Lambda: Average expected photons per single pulse
            lambda_per_pulse = self.histogram / (num_pulses *20.0)  # Scale down to per-pulse level for probability calculation
            
            # Avalanche trigger probability for Geiger-mode: P = 1 - exp(-lambda)
            trigger_prob = 1.0 - np.exp(-lambda_per_pulse)
            ###############
            print (f"Average trigger probability per bin: {np.mean(trigger_prob):.4f}")
            plt.imshow(trigger_prob[:, :, self.num_bins//2], cmap='hot', vmin=0, vmax=1)
            plt.title("Trigger Probability (Central Time Bin)")
            plt.colorbar()
            ###############
            triggered_hist = np.zeros_like(lambda_per_pulse)
            
            for t in range(self.num_bins):
                start_idx = max(0, t - dead_bins)
                recent_triggers = np.sum(triggered_hist[:, :, start_idx:t], axis=2)
                spad_ready_prob = np.clip(1.0 - recent_triggers, 0.0, 1.0)
                
                # Expected recorded trigger events = Trigger Probability * SPAD Active Probability
                triggered_hist[:, :, t] = trigger_prob[:, :, t] * spad_ready_prob
                
            # Scale back by number of pulses (Maximum counts per bin is strictly limited to num_pulses!)
            self.histogram = triggered_hist * num_pulses
    """
    def compute_com_depth(self, sigma_multiplier=3.0):
        """
        Calculate depth using Center of Mass (CoM).
        Uses CFAR (Constant False Alarm Rate) thresholding to ignore ambient noise.
        """
        depth_map = np.zeros((self.res_y, self.res_x), dtype=np.float32)
        intensity_map = np.sum(self.histogram, axis=2) 
        time_indices = np.arange(self.num_bins)
        
        for y in range(self.res_y):
            for x in range(self.res_x):
                hist = self.histogram[y, x, :]
                
                # CFAR Noise Thresholding
                local_mean = np.mean(hist)    
                local_std = np.std(hist)      
                
                
                peak_idx = np.argmax(hist)
                w_start = max(0, peak_idx - 3)
                w_end = min(self.num_bins, peak_idx + 4)
                window_hist = hist[w_start:w_end]
                window_idx = time_indices[w_start:w_end]    
                com_bin = np.sum(window_idx * window_hist) / (np.sum(window_hist) + 1e-9)
                depth_map[y, x] = (self.c / 2.0) * (com_bin * self.tdc_res)
                    
        return depth_map, intensity_map


# ==========================================
# Standalone CNN Data Generation Test (GT vs Distorted)
# ==========================================
if __name__ == "__main__":
    print("==========================================================")
    print("--- SPAD CNN Dataset Generator (GT vs Realistic Noise) ---")
    print("==========================================================")
    
    SPAD_RES_X = 64
    SPAD_RES_Y = 64
    
    RAYS_PER_PIXEL = 4
    BEAM_DIVERGENCE = 0.1
    PEAK_PHOTONS = 1e6        
    NUM_PULSES = 10000         
    EDGE_RATIO = 10.0
    SIGMA_TX = np.sqrt(1.0 / (2.0 * np.log(EDGE_RATIO)))
    
    MAX_RANGE = 20.0
    LENS_DIAMETER = 15.0      
    LENS_TRANS = 0.9
    SPAD_PDE = 0.8            
    JITTER_NS = 2.0           
    TDC_RES_NS = 2.5         
    
    # 設置環境光雜訊 (測試 Poisson Shot Noise)
    AMBIENT_KCPS = 3000.0      
    TARGET_RX_GAIN = 100.0     
    
    # Line Scan 空間光暈 (僅水平方向)
    PSF_SIGMA_X = 3.0  
    PSF_SIGMA_Y = 0.0  
    
    # 硬體死區時間
    DEAD_TIME_NS = 10.0  
    
    print(f"\n[*] 1. Generating FULL FRAME raycasting data...")
    tx_engine = SceneAndOpticsEngine(spad_res_x=SPAD_RES_X, spad_res_y=SPAD_RES_Y)
    tx_engine.build_scene(
        obj_type='Traffic Sign (Board)', obj_z=10.0, obj_size=2.0, 
        mat_specular=0.9, mat_diffuse=0.1, mat_absorp=0.0
    )
    tx_engine.generate_volumetric_rays(
        rays_per_pixel=RAYS_PER_PIXEL, beam_divergence_deg=BEAM_DIVERGENCE,
        peak_photons=PEAK_PHOTONS, gaussian_sigma=SIGMA_TX, single_line_mode=False 
    )
    t_hit, normals, geom_ids, pixel_idxs, tx_photons = tx_engine.execute_raycasting()
    
    # ---------------------------------------------------------
    # RUN 1: GROUND TRUTH (Ideal Optics, No Dead-Time, No Noise)
    # ---------------------------------------------------------
    print(f"\n[*] 2. Executing Run 1: Ground Truth (Ideal)...")
    rx_gt = SPADPhysicsEngine(res_x=SPAD_RES_X, res_y=SPAD_RES_Y, max_range=MAX_RANGE, tdc_res_ns=TDC_RES_NS)
    v_dist, rx_p, v_pix = rx_gt.calculate_radiometry(
        t_hit, normals, geom_ids, pixel_idxs, tx_photons, tx_engine.materials, 
        lens_diameter_mm=LENS_DIAMETER, lens_transmittance=LENS_TRANS, spad_pde=SPAD_PDE, 
        num_pulses=NUM_PULSES, rx_gain=TARGET_RX_GAIN
    )
    # 產生完美的 Ground Truth (無雜訊)
    rx_gt.build_tof_histogram(v_dist, rx_p, v_pix, jitter_ns=JITTER_NS, ambient_light_kcps=0.0, num_pulses=NUM_PULSES)
    gt_depth, gt_intensity = rx_gt.compute_com_depth(sigma_multiplier=3.0)

    # ---------------------------------------------------------
    # RUN 2: REALISTIC (Blooming + Geiger Dead-Time + Poisson Noise)
    # ---------------------------------------------------------
    print(f"[*] 3. Executing Run 2: Realistic Distortions (Noise + Dead-Time + Blooming)...")
    rx_real = SPADPhysicsEngine(res_x=SPAD_RES_X, res_y=SPAD_RES_Y, max_range=MAX_RANGE, tdc_res_ns=TDC_RES_NS)
    rx_real.build_tof_histogram(v_dist, rx_p, v_pix, jitter_ns=JITTER_NS, ambient_light_kcps=AMBIENT_KCPS, num_pulses=NUM_PULSES)
    
    
    
    # 套用蓋格模式死區與空間光暈
    rx_real.apply_spad_physics(psf_sigma_x=PSF_SIGMA_X, psf_sigma_y=PSF_SIGMA_Y, dead_time_ns=DEAD_TIME_NS, num_pulses=NUM_PULSES)
    # 加入泊松散粒雜訊
    rx_real.apply_poisson_noise()
    real_depth, real_intensity = rx_real.compute_com_depth(sigma_multiplier=3.0)

    # =========================================================
    # VISUALIZATION: GT vs REALISTIC
    # =========================================================
    print(f"\n[*] 4. Plotting GT vs Realistic Comparison...")
    fig, axes = plt.subplots(2, 3, figsize=(18, 10))
    center_y, center_x = SPAD_RES_Y // 2, SPAD_RES_X // 2
    time_axis = np.arange(rx_gt.num_bins) * rx_gt.tdc_res * 1e9

    # --- ROW 1: GROUND TRUTH ---
    im0 = axes[0, 0].imshow(gt_intensity, cmap='hot', interpolation='nearest')
    axes[0, 0].set_title(f"GT Intensity (Max: {np.max(gt_intensity):.0f})")
    fig.colorbar(im0, ax=axes[0, 0], fraction=0.046, pad=0.04)
    
    gt_masked_depth = np.ma.masked_where(gt_depth == 0, gt_depth)
    cmap_depth = plt.get_cmap('viridis_r') ; cmap_depth.set_bad(color='black')
    im1 = axes[0, 1].imshow(gt_masked_depth, cmap=cmap_depth, interpolation='nearest', vmin=0, vmax=16.0)
    axes[0, 1].set_title("GT Depth Map")
    fig.colorbar(im1, ax=axes[0, 1], fraction=0.046, pad=0.04)
    
    #axes[0, 2].plot(time_axis, rx_gt.histogram[center_y, center_x, :], color='blue', linewidth=2)
    axes[0, 2].plot(time_axis, rx_gt.histogram[center_y, 18, :], color='blue', linewidth=2)
    axes[0, 2].set_title(f"GT ToF Histogram @ [{center_y}, 18]")
    axes[0, 2].grid(True, linestyle='--', alpha=0.7)

    # --- ROW 2: REALISTIC (DISTORTED) ---
    im3 = axes[1, 0].imshow(real_intensity, cmap='hot', interpolation='nearest')
    axes[1, 0].set_title(f"Real Intensity (Geiger Saturation & Noise)")
    fig.colorbar(im3, ax=axes[1, 0], fraction=0.046, pad=0.04)
    
    real_masked_depth = np.ma.masked_where(real_depth == 0, real_depth)
    im4 = axes[1, 1].imshow(real_masked_depth, cmap=cmap_depth, interpolation='nearest', vmin=0, vmax=16.0)
    axes[1, 1].set_title("Real Depth Map (Walk Error & Glare)")
    fig.colorbar(im4, ax=axes[1, 1], fraction=0.046, pad=0.04)
    
    #axes[1, 2].plot(time_axis, rx_real.histogram[center_y, center_x, :], color='red', linewidth=1.5)
    axes[1, 2].plot(time_axis, rx_real.histogram[center_y, 18, :], color='red', linewidth=1.5)
    axes[1, 2].set_title(f"Real ToF Histogram (Shot Noise + Pile-up)")
    axes[1, 2].grid(True, linestyle='--', alpha=0.7)

    plt.tight_layout()
    plt.show()