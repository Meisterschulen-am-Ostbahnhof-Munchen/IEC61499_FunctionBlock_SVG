#!/usr/bin/env python3

import xml.etree.ElementTree as ET
import drawsvg as draw
import sys
import os

class EccRenderer:
    def __init__(self, fbt_path, output_path):
        self.fbt_path = fbt_path
        self.output_path = output_path
        
        # Configuration for ECC visualization
        self.cfg = {
            'font_family': 'Verdana, sans-serif',
            'font_mono': 'Consolas, monospace',
            'font_size_state': 12,
            'font_size_condition': 10,
            'font_size_comment': 10,
            'state_width': 120,
            'state_height': 60,
            'state_radius': 8,
            'arrow_size': 8,
            'colors': {
                'bg': '#ffffff',
                'border': '#000000',
                'state_fill': '#f5f5f5',
                'state_border': '#000000',
                'text': '#000000',
                'comment': '#666666',
                'transition': '#404040',
                'arrow': '#000000'
            }
        }
        
        # Add additional styling for ECActions
        self.cfg['ecaction_colors'] = {
            'algorithm_bg': '#e6f7e6',  # Light green
            'output_bg': '#ffe6e6',     # Light red
            'text': '#000000',
            'border': '#cccccc'
        }
        
        # Transition styling
        self.cfg['transition_colors'] = {
            'curve_bg': '#f0f0f0',
            'curve_border': '#404040'
        }
        
        # ECAction table dimensions
        self.cfg['ecaction_table'] = {
            'width': 200,
            'row_height': 25,
            'padding': 10,
            'corner_radius': 4
        }
        
        # Data structures for ECC elements
        self.states = []
        self.transitions = []
        self.transition_groups = {} # (source, dest) -> [transitions]
        self.incoming_transition_groups = {} # dest -> [transitions]
        self.block_name = ""
        self.node_layouts = {} # Final calculated positions
        self.min_x_fbt = float('inf')
        self.max_x_fbt = float('-inf')
        self.min_y_fbt = float('inf')
        self.max_y_fbt = float('-inf')
        
    def parse(self):
        """Parse the FBT file and extract ECC information."""
        try:
            tree = ET.parse(self.fbt_path)
        except FileNotFoundError:
            print(f"Error: File not found: {self.fbt_path}")
            return False
        except ET.ParseError:
            print(f"Error: Invalid XML in file: {self.fbt_path}")
            return False
            
        root = tree.getroot()
        
        # Get block name
        name_attr = root.get('Name')
        if name_attr:
            self.block_name = name_attr
        else:
            self.block_name = os.path.splitext(os.path.basename(self.fbt_path))[0]
        
        # Find ECC section
        ecc = root.find('.//ECC')
        if ecc is None:
            print(f"Warning: No ECC found in {self.fbt_path}")
            return False
            
        # Parse states
        for state_elem in ecc.findall('ECState'):
            state = {
                'name': state_elem.get('Name', 'Unnamed'),
                'comment': state_elem.get('Comment', ''),
                'x': float(state_elem.get('x', '0')),
                'y': float(state_elem.get('y', '0')),
                'actions': []
            }
            
            # Parse actions
            for action_elem in state_elem.findall('ECAction'):
                action = {
                    'algorithm': action_elem.get('Algorithm', ''),
                    'output': action_elem.get('Output', '')
                }
                state['actions'].append(action)
                
            self.states.append(state)

            # Update global FBT coordinate bounds
            self.min_x_fbt = min(self.min_x_fbt, state['x'])
            self.max_x_fbt = max(self.max_x_fbt, state['x'])
            self.min_y_fbt = min(self.min_y_fbt, state['y'])
            self.max_y_fbt = max(self.max_y_fbt, state['y'])
            
        # Parse transitions
        for trans_elem in ecc.findall('ECTransition'):
            transition = {
                'source': trans_elem.get('Source', ''),
                'destination': trans_elem.get('Destination', ''),
                'condition': trans_elem.get('Condition', ''),
                'comment': trans_elem.get('Comment', ''),
                'x': float(trans_elem.get('x', '0')),
                'y': float(trans_elem.get('y', '0'))
            }
            self.transitions.append(transition)
            
            # Update global FBT coordinate bounds
            self.min_x_fbt = min(self.min_x_fbt, transition['x'])
            self.max_x_fbt = max(self.max_x_fbt, transition['x'])
            self.min_y_fbt = min(self.min_y_fbt, transition['y'])
            self.max_y_fbt = max(self.max_y_fbt, transition['y'])
            
            # Group transitions for multi-line spacing
            key = tuple(sorted([transition['source'], transition['destination']]))
            if key not in self.transition_groups:
                self.transition_groups[key] = []
            self.transition_groups[key].append(transition)
            
            # Group incoming transitions for destination spacing
            dest_key = transition['destination']
            if dest_key not in self.incoming_transition_groups:
                self.incoming_transition_groups[dest_key] = []
            self.incoming_transition_groups[dest_key].append(transition)
            
        return True
        
    def _normalize_coordinates(self, x, y):
        """Convert raw coordinates to normalized canvas coordinates."""
        # Find coordinate bounds
        all_objects = self.states + self.transitions
        if not all_objects:
            return x, y  # No normalization possible
            
        # This is where the true min/max of the FBT coordinates are determined.
        # This will be used to translate the entire diagram to start from a reasonable origin (e.g., 0,0 or initial_padding).
        # These are instance variables set during parsing.

        # Initial padding around the content. This is not for fitting to canvas,
        # but to provide breathing room before layout.
        initial_padding = 50
        
        # Calculate a scale factor. Aim for the FBT content to fit roughly within 1000x600 initial viewport if large,
        # but don't force it if content is smaller.
        # The scale should only reduce large diagrams, not enlarge small ones unnecessarily.
        target_viewport_width = 1000
        target_viewport_height = 600
        
        fbt_content_width = (self.max_x_fbt - self.min_x_fbt) if (self.max_x_fbt - self.min_x_fbt) > 0 else 1
        fbt_content_height = (self.max_y_fbt - self.min_y_fbt) if (self.max_y_fbt - self.min_y_fbt) > 0 else 1
        
        scale = 1.0 # Default: no scaling
        # Only scale down if the content is larger than the target viewport
        if fbt_content_width > target_viewport_width or fbt_content_height > target_viewport_height:
            scale_w = target_viewport_width / fbt_content_width
            scale_h = target_viewport_height / fbt_content_height
            scale = min(scale_w, scale_h) * 0.9 # Slightly smaller to ensure padding, adjust as needed

        normalized_x = (x - self.min_x_fbt) * scale + initial_padding
        normalized_y = (y - self.min_y_fbt) * scale + initial_padding
        
        return normalized_x, normalized_y

    def _get_table_dimensions(self, actions):
        """Calculate dimensions for a 2-column action table."""
        if not actions:
            return 0, 0, 0, 0
        
        font_size = 10
        padding = 4
        cell_height = font_size + 4
        
        algos = [a['algorithm'] for a in actions]
        outputs = [a['output'] for a in actions]
        
        max_algo_w = max(len(a if a else '') * font_size * 0.6 for a in algos)
        max_output_w = max(len(o if o else '') * font_size * 0.6 for o in outputs)
        
        algo_col_w = max(80, max_algo_w + 2*padding)
        output_col_w = max(80, max_output_w + 2*padding)
        
        table_w = algo_col_w + output_col_w + 1
        table_h = len(actions) * cell_height + 2*padding
        
        return table_w, table_h, algo_col_w, output_col_w

    def calculate_dimensions(self):
        """Calculate fixed canvas dimensions for ECC visualization."""
        return (1200, 800)

    def _get_element_bbox(self, layout):
        """Calculate the bounding box for a state and its action table."""
        x, y, sw, sh = layout['x'], layout['y'], layout['sw'], layout['sh']
        tw, th = layout['tw'], layout['th']
        
        # State bounding box
        state_min_x = x - sw/2
        state_max_x = x + sw/2
        state_min_y = y - sh/2
        state_max_y = y + sh/2
        
        # Action table bounding box
        table_min_x = layout['tx'] if tw > 0 else state_max_x
        table_max_x = layout['tx'] + tw if tw > 0 else state_max_x
        table_min_y = layout['ty'] if tw > 0 else state_min_y
        table_max_y = layout['ty'] + th if tw > 0 else state_max_y
        
        # Combined bounding box
        min_x = min(state_min_x, table_min_x)
        max_x = max(state_max_x, table_max_x)
        min_y = min(state_min_y, table_min_y)
        max_y = max(state_max_y, table_max_y)
        
        return {'min_x': min_x, 'max_x': max_x, 'min_y': min_y, 'max_y': max_y}

    def _intersects(self, bbox1, bbox2):
        """Check if two bounding boxes intersect."""
        return not (bbox1['max_x'] < bbox2['min_x'] or bbox1['min_x'] > bbox2['max_x'] or
                    bbox1['max_y'] < bbox2['min_y'] or bbox1['min_y'] > bbox2['max_y'])

    def _bezier_point(self, t, p0, p1, p2, p3):
        """Calculate point on cubic Bezier curve"""
        x = (1-t)**3 * p0[0] + 3*(1-t)**2*t * p1[0] + 3*(1-t)*t**2 * p2[0] + t**3 * p3[0]
        y = (1-t)**3 * p0[1] + 3*(1-t)**2*t * p1[1] + 3*(1-t)*t**2 * p2[1] + t**3 * p3[1]
        return (x, y)

    def _bezier_derivative(self, t, p0, p1, p2, p3):
        """Calculate derivative (direction) at point on cubic Bezier"""
        dx = -3*(1-t)**2 * p0[0] + 3*(1-t)**2 * p1[0] - 6*t*(1-t) * p1[0] + 6*t*(1-t) * p2[0] - 3*t**2 * p2[0] + 3*t**2 * p3[0]
        dy = -3*(1-t)**2 * p0[1] + 3*(1-t)**2 * p1[1] - 6*t*(1-t) * p1[1] + 6*t*(1-t) * p2[1] - 3*t**2 * p2[1] + 3*t**2 * p3[1]
        return (dx, dy)

    def _draw_arrowhead_polygon(self, d, point, angle, color, arrow_size=12):
        """Draw an arrowhead as a filled polygon."""
        import math
        arrow_point1_x = point[0] - arrow_size * math.cos(angle - math.pi/6)
        arrow_point1_y = point[1] - arrow_size * math.sin(angle - math.pi/6)
        arrow_point2_x = point[0] - arrow_size * math.cos(angle + math.pi/6)
        arrow_point2_y = point[1] - arrow_size * math.sin(angle + math.pi/6)
        
        arrow_head = draw.Lines(point[0], point[1],
                               arrow_point1_x, arrow_point1_y,
                               arrow_point2_x, arrow_point2_y,
                               point[0], point[1],
                               fill=color, stroke=color, stroke_width=1)
        d.append(arrow_head)

    def _calculate_layout(self):
        """Calculate final positions for all states and tables based on normalized coordinates and resolve overlaps."""
        
        # Sort states primarily by X-coordinate, then by Y-coordinate
        sorted_states = sorted(self.states, key=lambda s: (self._normalize_coordinates(s['x'], s['y'])[0], self._normalize_coordinates(s['x'], s['y'])[1]))
        
        occupied_bboxes = [] # List of bounding boxes for already placed elements (state + its action table)
        
        for state in sorted_states:
            nx, ny = self._normalize_coordinates(state['x'], state['y'])
            
            # State size
            text_width = len(state['name']) * self.cfg['font_size_state'] * 0.6
            sw = max(80, text_width + 20)
            sh = self.cfg['font_size_state'] + 20
            
            # Table size
            tw, th, acw, ocw = self._get_table_dimensions(state['actions'])
            
            # Initial layout proposal
            current_layout = {
                'x': nx, 'y': ny,
                'sw': sw, 'sh': sh,
                'tw': tw, 'th': th,
                'acw': acw, 'ocw': ocw,
                'tx': nx + sw/2 + 10 if tw > 0 else 0, # Table X (initially to the right of the state)
                'ty': ny - sh/2 if tw > 0 else 0       # Table Y (aligned with state's top for connection line)
            }
            
            x_offset = 0
            y_offset = 0
            
            # Iterate through already placed elements to resolve overlaps
            for existing_layout in occupied_bboxes:
                existing_bbox = self._get_element_bbox(existing_layout)
                current_bbox = self._get_element_bbox(current_layout) # Recalculate with current offsets
                
                if self._intersects(current_bbox, existing_bbox):
                    # Check for predominant overlap direction
                    is_vertical_overlap = abs(current_bbox['min_x'] - existing_bbox['min_x']) < (current_bbox['max_x'] - current_bbox['min_x']) / 2 # X-overlap significant
                    is_horizontal_overlap = abs(current_bbox['min_y'] - existing_bbox['min_y']) < (current_bbox['max_y'] - current_bbox['min_y']) / 2 # Y-overlap significant
                    
                    if is_vertical_overlap and current_bbox['min_y'] < existing_bbox['max_y']:
                        # Predominantly vertical overlap, push down
                        needed_y_shift = existing_bbox['max_y'] - current_bbox['min_y'] # Add vertical padding
                        y_offset = max(y_offset, needed_y_shift)
                        
                    elif is_horizontal_overlap and current_bbox['min_x'] < existing_bbox['max_x']:
                        # Predominantly horizontal overlap, push right
                        needed_x_shift = existing_bbox['max_x'] - current_bbox['min_x'] + 70 # Add horizontal padding
                        x_offset = max(x_offset, needed_x_shift)
            
            current_layout['x'] += x_offset
            current_layout['y'] += y_offset
            if current_layout['tw'] > 0:
                current_layout['tx'] += x_offset
                current_layout['ty'] += y_offset
            
            self.node_layouts[state['name']] = current_layout
            occupied_bboxes.append(current_layout) # Store layout directly for easier recalculation of bbox
        
        # Iterative overlap resolution
        num_iterations = 50
        movement_damping = 0.8 # Reduce movement in each iteration
        ALIGNMENT_TOLERANCE = 20 # Max X-difference for states to be considered 'vertically aligned'
        
        for iteration in range(num_iterations):
            has_moved = False
            # Create a list of current bboxes for efficient intersection checking
            current_occupied_bboxes = [self._get_element_bbox(self.node_layouts[s['name']]) for s in sorted_states]

            # Identify vertically aligned groups for this iteration (re-evaluate as positions might shift)
            # This can be expensive if done every iteration, but crucial for maintaining alignment.
            # We can simplify by only grouping states that are already very close horizontally.
            vertically_aligned_groups = self._group_vertically_aligned_states(sorted_states)

            for i, state1 in enumerate(sorted_states):
                layout1 = self.node_layouts[state1['name']]
                bbox1 = current_occupied_bboxes[i]
                
                for j, state2 in enumerate(sorted_states):
                    if i >= j: continue # Avoid duplicate checks and self-comparison
                    
                    layout2 = self.node_layouts[state2['name']]
                    bbox2 = current_occupied_bboxes[j]
                    
                    if self._intersects(bbox1, bbox2):
                        has_moved = True
                        
                        # Check if state1 and state2 are in the same vertically aligned group
                        in_same_vertical_group = False
                        for group in vertically_aligned_groups.values():
                            if state1['name'] in group and state2['name'] in group:
                                in_same_vertical_group = True
                                break

                        # Calculate overlap amounts
                        overlap_x = max(0, min(bbox1['max_x'], bbox2['max_x']) - max(bbox1['min_x'], bbox2['min_x']))
                        overlap_y = max(0, min(bbox1['max_y'], bbox2['max_y']) - max(bbox1['min_y'], bbox2['min_y']))
                        
                        # Check if states are roughly vertically aligned (similar X-coordinates)
                        # Use ALIGNMENT_TOLERANCE for this comparison
                        are_vertically_aligned = abs(layout1['x'] - layout2['x']) < ALIGNMENT_TOLERANCE

                        # Overlap resolution logic: Prioritize vertical shifts within groups
                        if in_same_vertical_group or (are_vertically_aligned and overlap_y > overlap_x * 0.5) or (overlap_y > overlap_x * 1.5): 
                            # Prefer vertical shift (either in same group, or aligned with some vertical dominance, or dominant vertical overlap)
                            shift_amount = (overlap_y / 2 + 10) * movement_damping
                            if layout1['y'] < layout2['y']: # state1 is above state2
                                layout1['y'] -= shift_amount
                                layout2['y'] += shift_amount
                                if layout1['tw'] > 0: layout1['ty'] -= shift_amount
                                if layout2['tw'] > 0: layout2['ty'] += shift_amount
                            else:
                                layout1['y'] += shift_amount
                                layout2['y'] -= shift_amount
                                if layout1['tw'] > 0: layout1['ty'] += shift_amount
                                if layout2['tw'] > 0: layout2['ty'] -= shift_amount
                            
                            # If states are in the same vertical group, strictly no horizontal shift between them
                            if not in_same_vertical_group: # Only apply horizontal nudge if not strictly in the same vertical group
                                # Only apply a very small horizontal nudge if not perfectly aligned and minimal overlap
                                if overlap_x > 5 and not are_vertically_aligned: 
                                    small_horizontal_nudge = (overlap_x / 2 + 5) * movement_damping * 0.1 
                                    if layout1['x'] < layout2['x']:
                                        layout1['x'] -= small_horizontal_nudge
                                        layout2['x'] += small_horizontal_nudge
                                        if layout1['tw'] > 0: layout1['tx'] -= small_horizontal_nudge
                                        if layout2['tw'] > 0: layout2['tx'] += small_horizontal_nudge
                                    else:
                                        layout1['x'] += small_horizontal_nudge
                                        layout2['x'] -= small_horizontal_nudge
                                        if layout1['tw'] > 0: layout1['tx'] += small_horizontal_nudge
                                        if layout2['tw'] > 0: layout2['tx'] -= small_horizontal_nudge

                        else: # Primarily horizontal overlap (or balanced but not vertically aligned or not in same group)
                            shift_amount = (overlap_x / 2 + 10) * movement_damping # Add padding, damp movement
                            if layout1['x'] < layout2['x']: # state1 is to the left of state2
                                layout1['x'] -= shift_amount
                                layout2['x'] += shift_amount
                                if layout1['tw'] > 0: layout1['tx'] -= shift_amount
                                if layout2['tw'] > 0: layout2['tx'] += shift_amount
                            else:
                                layout1['x'] += shift_amount
                                layout2['x'] -= shift_amount
                                if layout1['tw'] > 0: layout1['tx'] += shift_amount
                                if layout2['tw'] > 0: layout2['tx'] -= shift_amount
            if not has_moved: # No more overlaps, layout is stable
                break

    def _group_vertically_aligned_states(self, states_list):
        """Groups states that are vertically aligned based on their X-coordinates."""
        alignment_group_tolerance = 2 # Pixels: states within this X-range are grouped
        
        groups = {} # Representative X-coord -> [list of state names]
        
        for state in states_list:
            layout = self.node_layouts[state['name']]
            state_x = layout['x']
            
            found_group = False
            for group_x, group_members in groups.items():
                if abs(state_x - group_x) < alignment_group_tolerance:
                    groups[group_x].append(state['name'])
                    found_group = True
                    break
            
            if not found_group:
                groups[state_x] = [state['name']]
                
        # Filter out groups with only one member, as they don't need special vertical alignment handling
        # Also, use a stable key for each group (e.g., the minimum x-coordinate of its members)
        final_groups = {}
        for group_x, members in groups.items():
            if len(members) > 1:
                # Find the min x of the members in this group to use as a stable key
                min_member_x = min(self.node_layouts[m]['x'] for m in members)
                final_groups[min_member_x] = members
                
        return final_groups

    def draw_state_base(self, d, state_name):
        """Draw a single ECState with text-sized rectangle."""
        l = self.node_layouts[state_name]
        x, y = l['x'], l['y']
        sw, sh = l['sw'], l['sh']
        
        # Draw state rectangle
        rect = draw.Rectangle(
            x - sw/2, y - sh/2, sw, sh,
            fill=self.cfg['colors']['state_fill'],
            stroke=self.cfg['colors']['state_border'],
            stroke_width=2,
            rx=self.cfg['state_radius'],
            ry=self.cfg['state_radius']
        )
        d.append(rect)
        
        # Draw state name
        name_text = draw.Text(
            state_name,
            font_size=self.cfg['font_size_state'],
            x=x, y=y,
            center=True,
            fontWeight='bold',
            font_family=self.cfg['font_family'],
            fill=self.cfg['colors']['text']
        )
        d.append(name_text)
        
    def draw_state_with_actions(self, d, state):
        """Draw a state with its action table based on calculated layout."""
        state_name = state['name']
        l = self.node_layouts[state_name]
        
        # Draw base
        self.draw_state_base(d, state_name)
        
        # Draw table if it exists
        if l['tw'] > 0:
            action_rows = []
            for action in state['actions']:
                action_rows.append((action['algorithm'], action['output']))
            
            self._draw_two_column_action_table(d, action_rows, state_name)
    
    def _draw_two_column_action_table(self, d, action_rows, state_name):
        """Draw 2-column action table using layout data."""
        l = self.node_layouts[state_name]
        tx, ty = l['tx'], l['ty']
        tw, th = l['tw'], l['th']
        acw, ocw = l['acw'], l['ocw']
        
        font_size = 10
        padding = 4
        cell_height = font_size + 4
        
        # Draw table background
        table_rect = draw.Rectangle(
            tx, ty, tw, th,
            fill='#ffffff', stroke='#cccccc', stroke_width=1,
            rx=4, ry=4
        )
        d.append(table_rect)
        
        # Draw connection line from state to table
        sx = l['x'] + l['sw']/2
        sy = l['y']
        d.append(draw.Line(sx, sy, tx, ty + padding + cell_height/2, stroke="#000000", stroke_width=2))
        
        # Column separator
        separator_x = tx + acw
        d.append(draw.Line(separator_x, ty, separator_x, ty + th, stroke='#cccccc', stroke_width=1))
        
        current_y = ty + padding
        for i, (algo, output) in enumerate(action_rows):
            # Algorithm cell
            d.append(draw.Rectangle(tx, current_y, acw, cell_height, fill='#e6f7e6', stroke='#cccccc', stroke_width=0.5))
            d.append(draw.Text(algo if algo else '', font_size=font_size, x=tx + acw/2, y=current_y + cell_height/2 + 1,
                              center=True, font_family=self.cfg['font_mono'], fill='#000000'))
            
            # Output cell
            d.append(draw.Rectangle(tx + acw + 1, current_y, ocw, cell_height, fill='#ffe6e6', stroke='#cccccc', stroke_width=0.5))
            d.append(draw.Text(output if output else '', font_size=font_size, x=tx + acw + 1 + ocw/2, y=current_y + cell_height/2 + 1,
                              center=True, font_family=self.cfg['font_mono'], fill='#000000'))
            
            current_y += cell_height
            if i < len(action_rows) - 1:
                d.append(draw.Line(tx, current_y, tx + tw, current_y, stroke='#cccccc', stroke_width=0.5))

    def _check_for_intermediate_states(self, x1, y1, x2, y2, source_name, dest_name, tolerance=10):
        """
        Check for any states that lie between the source and destination points,
        within a given horizontal or vertical tolerance.
        Returns (detour_axis, detour_direction, obstruction_count).
        """
        # Determine the primary axis of alignment
        is_horizontal_alignment = abs(y1 - y2) < self.cfg['state_height'] # Roughly same Y-axis
        is_vertical_alignment = abs(x1 - x2) < self.cfg['state_width'] # Roughly same X-axis

        if not is_horizontal_alignment and not is_vertical_alignment:
            return None, None, 0 # Not aligned enough to warrant special intermediate state check

        min_x, max_x = min(x1, x2), max(x1, x2)
        min_y, max_y = min(y1, y2), max(y1, y2)

        obstructing_states_vertical = [] # Stores (state_y, direction)
        obstructing_states_horizontal = [] # Stores (state_x, direction)
        obstruction_count = 0

        for state_name, layout in self.node_layouts.items():
            if state_name == source_name or state_name == dest_name:
                continue

            state_bbox = self._get_element_bbox(layout)

            # Expand the bounding box for checking intersection with the line
            expanded_min_x = state_bbox['min_x'] - tolerance
            expanded_max_x = state_bbox['max_x'] + tolerance
            expanded_min_y = state_bbox['min_y'] - tolerance
            expanded_max_y = state_bbox['max_y'] + tolerance
            
            # Check for intersection with the path segment between (x1,y1) and (x2,y2)
            # Simplified check: if any part of the state bbox falls within the rectangle defined by min/max x/y of the path
            # and is between the start and end of the path on the relevant axis.

            # Horizontal alignment: check for vertical overlap
            if is_horizontal_alignment:
                if (expanded_min_y < max_y and expanded_max_y > min_y and
                    ((state_bbox['min_x'] > min_x and state_bbox['min_x'] < max_x) or
                     (state_bbox['max_x'] > min_x and state_bbox['max_x'] < max_x) or
                     (state_bbox['min_x'] < min_x and state_bbox['max_x'] > max_x))):
                    
                    obstruction_count += 1
                    if layout['y'] < (y1 + y2) / 2: # State is above the line
                        obstructing_states_vertical.append((layout['y'], 1)) # Detour down
                    else:
                        obstructing_states_vertical.append((layout['y'], -1)) # Detour up

            # Vertical alignment: check for horizontal overlap
            if is_vertical_alignment:
                if (expanded_min_x < max_x and expanded_max_x > min_x and
                    ((state_bbox['min_y'] > min_y and state_bbox['min_y'] < max_y) or
                     (state_bbox['max_y'] > min_y and state_bbox['max_y'] < max_y) or
                     (state_bbox['min_y'] < min_y and state_bbox['max_y'] > max_y))):
                    
                    obstruction_count += 1
                    if layout['x'] < (x1 + x2) / 2: # State is to the left of the line
                        obstructing_states_horizontal.append((layout['x'], 1)) # Detour right
                    else:
                        obstructing_states_horizontal.append((layout['x'], -1)) # Detour left
                        
        # Consolidate detour direction
        detour_axis = None
        detour_direction = None

        if obstructing_states_vertical:
            detour_axis = 'vertical'
            # Decide overall vertical detour direction: sum up directions, or pick majority
            sum_directions = sum(d for _, d in obstructing_states_vertical)
            if sum_directions > 0: # More states below, push down
                detour_direction = 1
            elif sum_directions < 0: # More states above, push up
                detour_direction = -1
            else: # Equal number above/below, pick one arbitrarily or based on max extent
                detour_direction = 1 # Default to push down if balanced

        elif obstructing_states_horizontal:
            detour_axis = 'horizontal'
            # Decide overall horizontal detour direction
            sum_directions = sum(d for _, d in obstructing_states_horizontal)
            if sum_directions > 0: # More states to the right, push right
                detour_direction = 1
            elif sum_directions < 0: # More states to the left, push left
                detour_direction = -1
            else: # Equal number left/right, default to push right
                detour_direction = 1

        return detour_axis, detour_direction, obstruction_count

    def _draw_transition_label(self, d, transition, lx, ly, min_x_bound, max_x_bound, min_y_bound, max_y_bound, detour_axis, detour_direction, obstruction_count):
        """Draws a transition label, handling stacking and detours."""
        if transition['condition']:
            cond = transition['condition']
            tw = len(cond) * 6.5 + 8
            th = 15
            
            # Key for same states (order-independent pair)
            pair_key = tuple(sorted([transition['source'], transition['destination']]))
            if pair_key not in self.label_boxes:
                self.label_boxes[pair_key] = []

            # Offset logic only for labels between the same states (stack on Y axis)
            original_ly = ly # Store original ly before collision adjustments
            for _ in range(15):
                collision = False
                for (olx, oly, otw, oth) in self.label_boxes[pair_key]:
                    # Check overlap with labels of the SAME pair
                    if (lx - tw/2 < olx + otw/2 and lx + tw/2 > olx - otw/2 and 
                        ly - th/2 < oly + oth/2 and ly + th/2 > oly - oth/2):
                        ly += 18 # Vertical stacking
                        collision = True
                        break
                if not collision: break

            # Apply detour specific label adjustments if detour was active and there's enough obstruction
            if obstruction_count >= 2 and detour_direction is not None:
                label_detour_push = 0 # How much to push the label further out
                if detour_axis == 'vertical': # Horizontal alignment, detour vertically
                    ly = original_ly + (label_detour_push * detour_direction)
                elif detour_axis == 'horizontal': # Vertical alignment, detour horizontally
                    lx = lx + (label_detour_push * detour_direction)

            # Force constraint: must be between the start and destination states
            # Horizontal check
            lx = max(min_x_bound, min(lx, max_x_bound))
            # Vertical check (only if they aren't horizontal)
            if abs(min_y_bound - max_y_bound) > 20: # If there's significant vertical spread
                ly = max(min_y_bound, min(ly, max_y_bound))

            self.label_boxes[pair_key].append((lx, ly, tw, th))

            group = draw.Group(transform=f'translate({lx},{ly})')
            group.append(draw.Rectangle(-tw/2, -th/2, tw, th, fill='#ffffff', opacity=0.9, rx=3, ry=3))
            group.append(draw.Text(cond, font_size=self.cfg['font_size_condition'], x=0, y=3.5, 
                                  center=True, font_family=self.cfg['font_mono'], fill=self.cfg['colors']['text']))
            d.append(group)

    def draw_transition(self, d, transition, index=0):
        """Draw a single ECTransition with parallel offsets."""
        source_name = transition['source']
        dest_name = transition['destination']
        
        l1 = self.node_layouts.get(source_name)
        l2 = self.node_layouts.get(dest_name)
        
        if not l1 or not l2:
            return
            
        # Get base centers
        x1, y1 = l1['x'], l1['y']
        x2, y2 = l2['x'], l2['y']
        
        # Determine total transitions for this pair to center the spread (for source spreading)
        key = tuple(sorted([source_name, dest_name]))
        total_source_dest_trans = len(self.transition_groups.get(key, [1]))

        # Determine total incoming transitions for the destination state (for destination spreading)
        incoming_trans_for_dest = self.incoming_transition_groups.get(dest_name, [])
        total_incoming_trans = len(incoming_trans_for_dest)
        dest_idx = incoming_trans_for_dest.index(transition) if transition in incoming_trans_for_dest else 0

        # Calculate bounding boxes for connection points
        def get_connection_point(layout, other_x, other_y, idx, total, is_destination=False):
            spacing = 15
            
            if is_destination:
                # Calculate offset for incoming transitions spread across the top of the state
                available_width = layout['sw'] # Use the full width of the state
                
                effective_spacing = spacing
                if total > 1 and (total * spacing) > available_width:
                    effective_spacing = available_width / total
                
                total_effective_width = (total - 1) * effective_spacing
                start_x_offset = -total_effective_width / 2
                offset = start_x_offset + idx * effective_spacing
                
                px = layout['x'] + offset
                if other_y > layout['y']: # Source is below destination
                    py = layout['y'] + layout['sh']/2 # Connect to bottom
                    return px, py, ('v', 1) # 'v' for vertical, 1 for downward direction
                else:
                    py = layout['y'] - layout['sh']/2 # Connect to top
                    return px, py, ('v', -1) # 'v' for vertical, -1 for upward direction
            else:
                offset = (idx - (total - 1) / 2) * spacing
                
                dx = other_x - layout['x']
                dy = other_y - layout['y']

                source_left_bound = layout['x'] - layout['sw']/2
                source_right_bound = layout['x'] + layout['sw']/2

                # Prioritize horizontal connection if destination is clearly to the left or right
                # Use a small tolerance for 'clear'
                HORIZONTAL_PRIORITY_THRESHOLD = 20

                if other_x < source_left_bound - HORIZONTAL_PRIORITY_THRESHOLD: # Destination is to the left
                    px = layout['x'] - layout['sw']/2
                    py = layout['y'] + offset
                    return px, py, ('h', -1) # 'h' for horizontal, -1 for leftward direction
                elif other_x > source_right_bound + HORIZONTAL_PRIORITY_THRESHOLD: # Destination is to the right
                    px = layout['x'] + layout['sw']/2
                    py = layout['y'] + offset
                    return px, py, ('h', 1) # 'h' for horizontal, 1 for rightward direction
                
                # If not clearly left/right, then check for directly below (vertical from bottom)
                # X_ALIGNMENT_THRESHOLD for being 'directly below' horizontal tolerance
                X_ALIGNMENT_THRESHOLD_BELOW = 30
                if abs(dx) < X_ALIGNMENT_THRESHOLD_BELOW and dy > 0: # If destination is directly below and lower on Y
                    px = layout['x'] + offset
                    py = layout['y'] + layout['sh']/2 # Bottom of source state
                    return px, py, ('v', 1) # 'v' for vertical, 1 for downward direction
                
                # Default connection for cases not covered above.
                # If destination is below, try to connect from the side of the source.
                if dy > 0: # Destination is below the source
                    # Choose side based on which is closer to the destination's x
                    left_side_x_dist = abs((layout['x'] - layout['sw']/2) - other_x)
                    right_side_x_dist = abs((layout['x'] + layout['sw']/2) - other_x)
                    
                    if left_side_x_dist < right_side_x_dist: # Left side is closer
                        px = layout['x'] - layout['sw']/2
                        py = layout['y'] + offset
                        return px, py, ('h', -1) # 'h' for horizontal, -1 for leftward direction
                    else: # Right side is closer or equal
                        px = layout['x'] + layout['sw']/2
                        py = layout['y'] + offset
                        return px, py, ('h', 1) # 'h' for horizontal, 1 for rightward direction
                else: # Destination is above or roughly horizontal, connect from top
                    px = layout['x'] + offset
                    py = layout['y'] - layout['sh']/2 # Top of source state
                    return px, py, ('v', -1) # 'v' for vertical, -1 for upward direction

        # Self-loop
        if source_name == dest_name:
            sw, sh = l1['sw'], l1['sh']
            loop_path = draw.Path(stroke='#404040', stroke_width=1.2, fill='none')
            # Offset loop height for multiple transitions
            loop_h = 40 + index * 25
            # Draw below the rectangle
            loop_path.M(x1 + sw/4, y1 + sh/2)
            loop_path.C(x1 + sw, y1 + sh + loop_h, x1 - sw, y1 + sh + loop_h, x1 - sw/4, y1 + sh/2)
            d.append(loop_path)

            # Add arrowhead for self-loop
            t_arrow = 1.0 # Point at the exact end of the curve
            p0_loop = (x1 + sw/4, y1 + sh/2)
            p1_loop = (x1 + sw, y1 + sh + loop_h)
            p2_loop = (x1 - sw, y1 + sh + loop_h)
            p3_loop = (x1 - sw/4, y1 + sh/2)

            arrow_point_loop = self._bezier_point(t_arrow, p0_loop, p1_loop, p2_loop, p3_loop)
            arrow_deriv_loop = self._bezier_derivative(t_arrow, p0_loop, p1_loop, p2_loop, p3_loop)
            
            import math
            angle_loop = math.atan2(arrow_deriv_loop[1], arrow_deriv_loop[0])

            arrow_color = self.cfg['colors']['transition']
            self._draw_arrowhead_polygon(d, arrow_point_loop, angle_loop, arrow_color, arrow_size=self.cfg['arrow_size'])

            # Calculate label position for self-loop (midpoint of the top arc)
            # We'll approximate using the control points
            mid_x = (x1 + sw/4 + x1 - sw/4) / 2 # Midpoint of the horizontal span of the curve below the state
            mid_y = y1 + sh/2 + loop_h / 2 # Approx midpoint vertically

            # For label on self-loop, the bounds are generally around the state itself
            state_bbox = self._get_element_bbox(l1)
            min_x_bound = state_bbox['min_x']
            max_x_bound = state_bbox['max_x']
            min_y_bound = state_bbox['min_y'] # Allow label to be above if needed
            max_y_bound = state_bbox['max_y'] + loop_h # Extend down for the loop

            # Call the label drawing function for the self-loop
            self._draw_transition_label(d, transition, mid_x, mid_y, min_x_bound, max_x_bound, min_y_bound, max_y_bound, None, None, 0)
            
        else:
            sx, sy, s_side = get_connection_point(l1, x2, y2, index, total_source_dest_trans, is_destination=False)
            ex, ey, e_side = get_connection_point(l2, x1, y1, dest_idx, total_incoming_trans, is_destination=True)
            
            lx, ly, min_x_bound, max_x_bound, min_y_bound, max_y_bound, detour_axis, detour_direction, obstruction_count = \
                self._draw_curved_transition(d, sx, sy, ex, ey, transition, index, s_side, e_side)
            
            self._draw_transition_label(d, transition, lx, ly, min_x_bound, max_x_bound, min_y_bound, max_y_bound, detour_axis, detour_direction, obstruction_count)


    def _draw_curved_transition(self, d, x1, y1, x2, y2, transition, index, s_side, e_side):
        """Draw a curved transition line and return label parameters."""
        import math
        dx = x2 - x1
        dy = y2 - y1
        dist = math.sqrt(dx*dx + dy*dy) or 1
        
        Y_AXIS_THRESHOLD = 20 # Pixels
        X_AXIS_THRESHOLD = 20 # Pixels

        # Check for intermediate states and determine if a detour is needed
        detour_axis, detour_direction, obstruction_count = self._check_for_intermediate_states(x1, y1, x2, y2, transition['source'], transition['destination'])
        
        # Adjust detour_offset based on obstruction_count
        if obstruction_count > 1:
            detour_offset = 140 # Further increase for multiple obstructions
        elif obstruction_count > 0:
            detour_offset = 100 # Increased offset if any obstruction
        else:
            detour_offset = 70 # Base offset

        if abs(y1 - y2) < Y_AXIS_THRESHOLD or abs(x1 - x2) < X_AXIS_THRESHOLD: # If source and destination are on roughly the same Y-axis
            # Less aggressive curving (closer to previous behavior)
            straight_len = min(dist * 0.2, 40 + index * 5) # Keep original straight_len logic

            if s_side[0] == 'h':
                cx1 = x1 + (straight_len * s_side[1])
                cy1 = y1
            else:
                cx1 = x1
                cy1 = y1 + (straight_len * s_side[1])
                
            if e_side[0] == 'h':
                cx2 = x2 + (straight_len * e_side[1])
                cy2 = y2
            else:
                cx2 = x2
                cy2 = y2 + (straight_len * e_side[1])

            # Apply detour if needed for aligned transitions
            if detour_axis == 'vertical' and detour_direction is not None and obstruction_count >= 2: # Horizontal alignment, detour vertically
                cy1 += detour_offset * detour_direction
                cy2 += detour_offset * detour_direction
            elif detour_axis == 'horizontal' and detour_direction is not None and obstruction_count >= 2: # Vertical alignment, detour horizontally
                cx1 += detour_offset * detour_direction
                cx2 += detour_offset * detour_direction

        else:
            # More aggressive L-shaped curving
            # Base length for control point extension. More aggressive for longer distances.
            # Add parallel_spacing for distinct parallel lines.
            base_extension_len = max(80, dist * 0.4) + index * 15 # 15 is parallel_spacing from get_connection_point

            # Control Point 1 (cx1, cy1) - Extends straight from the source
            if s_side[0] == 'h': # Horizontal start from source
                cx1 = x1 + base_extension_len * s_side[1]
                cy1 = y1
            else: # Vertical start from source
                cx1 = x1
                cy1 = y1 + base_extension_len * s_side[1]
                
            # Control Point 2 (cx2, cy2) - Aligns with destination, but significantly "out" (above)
            # Since end is always vertical (top of destination), e_side is ('v', -1)
            cx2 = x2 # Horizontal alignment with destination's x
            
            # Calculate vertical pull-up for cy2. Ensure it's significantly above y2.
            # The pull-up amount scales with distance and also has a minimum to ensure a clear curve.
            cy2_pull_up = max(base_extension_len, abs(dy) * 0.5) # Use abs(dy) from current context
            # Adjust curve direction based on e_side (destination connection direction)
            cy2 = y2 + (cy2_pull_up * e_side[1]) # Use e_side[1] to determine push direction (up or down)

            # Apply detour if needed for non-aligned transitions (this will likely override L-shape slightly)
            if detour_axis == 'vertical' and detour_direction is not None and obstruction_count >= 2:
                # For L-shape, if we need to detour vertically, it means we need to adjust the horizontal segment
                # of the L-shape (the part that goes out from the source or into the destination)
                cy1 += detour_offset * detour_direction
                cy2 += detour_offset * detour_direction
            elif detour_axis == 'horizontal' and detour_direction is not None and obstruction_count >= 2:
                # For L-shape, if we need to detour horizontally, it means we need to adjust the vertical segment
                # of the L-shape.
                cx1 += detour_offset * detour_direction
                cx2 += detour_offset * detour_direction
            
        # Draw path
        path = draw.Path(stroke=self.cfg['colors']['transition'], stroke_width=1.2, fill='none')
        path.M(x1, y1)
        path.C(cx1, cy1, cx2, cy2, x2, y2)
        d.append(path)

        # Add arrowhead using the new method (at t=1.0 for exact curve end)
        t_arrow = 1.0
        arrow_point = self._bezier_point(t_arrow, (x1, y1), (cx1, cy1), (cx2, cy2), (x2, y2))
        arrow_deriv = self._bezier_derivative(t_arrow, (x1, y1), (cx1, cy1), (cx2, cy2), (x2, y2))
        
        # Calculate angle for the arrowhead
        import math
        angle = math.atan2(arrow_deriv[1], arrow_deriv[0])
        
        # Determine arrow color (use configured transition color)
        arrow_color = self.cfg['colors']['transition']
        self._draw_arrowhead_polygon(d, arrow_point, angle, arrow_color, arrow_size=self.cfg['arrow_size'])
        
        # Label position at t=0.5
        lx = 0.125*x1 + 0.375*cx1 + 0.375*cx2 + 0.125*x2
        ly = 0.125*y1 + 0.375*cy1 + 0.375*cy2 + 0.125*y2

        # Determine label bounds (min/max x/y of the path and connected states)
        min_x_bound = min(x1, x2, cx1, cx2)
        max_x_bound = max(x1, x2, cx1, cx2)
        min_y_bound = min(y1, y2, cy1, cy2)
        max_y_bound = max(y1, y2, cy1, cy2)

        return lx, ly, min_x_bound, max_x_bound, min_y_bound, max_y_bound, detour_axis, detour_direction, obstruction_count

    def draw(self):
        """Draw the complete ECC diagram."""
        # Calculate initial layout and resolve overlaps
        self._calculate_layout()
        self.label_boxes = {} # Initialize label tracking by state pair
        
        # Determine dynamic canvas width and height based on the layout after overlap resolution
        min_x_content = float('inf')
        max_x_content = 0
        min_y_content = float('inf')
        max_y_content = 0
        if self.node_layouts:
            for state_name, layout in self.node_layouts.items():
                bbox = self._get_element_bbox(layout)
                min_x_content = min(min_x_content, bbox['min_x'])
                max_x_content = max(max_x_content, bbox['max_x'])
                min_y_content = min(min_y_content, bbox['min_y'])
                max_y_content = max(max_y_content, bbox['max_y'])
        
        # Ensure a minimum width/height and add some padding
        x_shift = 0
        if self.node_layouts and min_x_content < 50:
            x_shift = 50 - min_x_content # keep the left edge inside the canvas
        dynamic_width = max(1200, max_x_content + x_shift + 100) # 100 for right padding
        dynamic_height = max(800, max_y_content + 100) # 100 for bottom padding

        # Calculate vertical shift for centering
        y_shift = 0
        if self.node_layouts:
            content_height = max_y_content - min_y_content
            available_vertical_space = dynamic_height - content_height
            # Adjust for title (approx 50px for title and top padding)
            title_offset = 50
            # If there's content, ensure min_y_content is not negative after shift, and consider title area
            if min_y_content is not float('inf'):
                current_top_margin = min_y_content
                current_bottom_margin = dynamic_height - max_y_content
                
                # Only shift if there's significant imbalance or content starts too low
                if abs(current_top_margin - current_bottom_margin) > 20 or current_top_margin < title_offset:
                    desired_top_margin = max(title_offset, available_vertical_space / 2)
                    y_shift = desired_top_margin - current_top_margin

            # Apply vertical shift to all node layouts
            for layout_key in self.node_layouts:
                self.node_layouts[layout_key]['x'] += x_shift
                if self.node_layouts[layout_key]['tw'] > 0:
                    self.node_layouts[layout_key]['tx'] += x_shift
                self.node_layouts[layout_key]['y'] += y_shift
                if self.node_layouts[layout_key]['tw'] > 0:
                    self.node_layouts[layout_key]['ty'] += y_shift
        
        d = draw.Drawing(dynamic_width, dynamic_height, origin=(0, 0))
        
        # Background
        d.append(draw.Rectangle(0, 0, dynamic_width, dynamic_height, fill=self.cfg['colors']['bg']))
        
        # Title
        d.append(draw.Text(f"ECC: {self.block_name}", font_size=14, x=dynamic_width//2, y=25, center=True,
                          fontWeight='bold', font_family=self.cfg['font_family'], fill='#000000'))
        
        # Draw all states with ECAction tables, sorted left-to-right
        sorted_states = sorted(self.states, key=lambda s: self.node_layouts[s['name']]['x'])
        for state in sorted_states:
            self.draw_state_with_actions(d, state)
            
        # Draw transitions (using grouped indices for spacing)
        drawn_counts = {} # key -> count
        for transition in self.transitions:
            key = tuple(sorted([transition['source'], transition['destination']]))
            idx = drawn_counts.get(key, 0)
            self.draw_transition(d, transition, idx)
            drawn_counts[key] = idx + 1
            
        # Save SVG
        d.save_svg(self.output_path)
        print(f"ECC SVG created: {self.output_path}")
        return True

# --- Batch Processing ---
def draw_ecc_to_svg_loop(source_dir, target_dir, file_extension=".fbt"):
    """Process all FBT files in a directory and generate ECC SVGs."""
    import glob
    import os
    
    source_dir = source_dir or '.'
    target_dir = target_dir or '.'
    
    # Find all FBT files
    files = glob.glob(os.path.join(source_dir, f"*{file_extension}"))
    
    if not files:
        print(f"No {file_extension} files found in {source_dir}")
        return
        
    print(f"Processing {len(files)} files...")
    
    # Create target directory if it doesn't exist
    os.makedirs(target_dir, exist_ok=True)
    
    for fbt_file in files:
        output_file = os.path.join(target_dir, 
                                  os.path.basename(fbt_file).replace(file_extension, "_ecc.svg"))
        
        renderer = EccRenderer(fbt_file, output_file)
        if renderer.parse():
            renderer.draw()

# --- Single File Processing ---
def draw_ecc_to_svg(fbt_file, target_dir, file_extension=".fbt"):
    """Process a single FBT file and generate ECC SVG."""
    # Create target directory if it doesn't exist
    if not os.path.exists(target_dir):
        os.makedirs(target_dir, exist_ok=True)
        print(f"Created directory: {target_dir}")
    
    output_file = os.path.join(target_dir, 
                              os.path.basename(fbt_file).replace(file_extension, "_ecc.svg"))
    print(f"Processing FBT file: {fbt_file} -> {output_file}")
    
    renderer = EccRenderer(fbt_file, output_file)
    if renderer.parse():
        renderer.draw()
        return True
    return False

if __name__ == "__main__":
    if len(sys.argv) == 3:
        # Single file mode: ecc_to_svg.py input.fbt output.svg
        input_file = sys.argv[1]
        output_file = sys.argv[2]
        renderer = EccRenderer(input_file, output_file)
        if not renderer.parse():
            sys.exit(1)
        renderer.draw()
    else:
        # Default batch mode for current directory
        draw_ecc_to_svg_loop("./", "./")
